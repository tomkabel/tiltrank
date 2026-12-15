// node --experimental-strip-types --test extensions/
// No framework: node:test is built in. rubric.py is the reference for the
// sanitiser, so the parity test runs it rather than restating its rules here.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import test from "node:test";
import tiltrank, { sanitiseLabel } from "./tiltrank.ts";

const SCRIPTS = fileURLToPath(new URL("../.claude/skills/tiltrank/scripts/", import.meta.url));

function pythonSanitise(inputs: string[]): string[] {
	const out = execFileSync(
		"python3",
		["-c", "import json,sys,rubric; print(json.dumps([rubric.sanitise_label(x) for x in json.load(sys.stdin)]))"],
		{ cwd: SCRIPTS, input: JSON.stringify(inputs), encoding: "utf8" },
	);
	return JSON.parse(out);
}

test("sanitiseLabel matches rubric.py on fixed and random inputs", { timeout: 30_000 }, () => {
	const pool = ["a", " ", "\n", "\t", "​", "‮", " ", "　", " ", "é", "é", "😀", "x", "-"];
	let seed = 20261110;
	const rand = () => ((seed = (seed * 1103515245 + 12345) % 2 ** 31) / 2 ** 31);
	const inputs = [
		"Blue-green\ndeploy\r\nrm -rf /",
		"A‮B",
		"😀".repeat(130),
		"a".repeat(118) + "😀😀",
		"  padded  ",
	];
	for (let i = 0; i < 300; i++) {
		const n = Math.floor(rand() * 140);
		inputs.push(Array.from({ length: n }, () => pool[Math.floor(rand() * pool.length)]).join(""));
	}
	const expected = pythonSanitise(inputs);
	inputs.forEach((s, i) => assert.equal(sanitiseLabel(s), expected[i], JSON.stringify(s)));
});

// --- the tool, driven through a fake pi + ctx.ui --------------------------- //

type Ui = { select: Function; input: Function };

function tool() {
	let registered: any;
	tiltrank({ registerTool: (t: any) => (registered = t), registerCommand: () => {} } as any);
	return (params: any, ui: Ui) => registered.execute("id", params, undefined, undefined, { ui });
}

const never = (_: unknown, __: unknown, opts?: { signal?: AbortSignal }) =>
	new Promise((_res, rej) => opts?.signal?.addEventListener("abort", () => rej(new Error("aborted"))));

const ask = (options: string[], extra: object = {}) => ({
	questions: [{ question: "Which?", options: options.map((label) => ({ label })), ...extra }],
});

function payload(result: any) {
	return JSON.parse(result.content[0].text);
}

test("timeoutMs must be a finite positive number within bounds", { timeout: 10_000 }, async () => {
	const run = tool();
	for (const bad of [Number.NaN, -1, 0, Number.POSITIVE_INFINITY, 10 ** 12]) {
		const res = await run({ ...ask(["A", "B"]), timeoutMs: bad }, { select: async () => "B", input: never });
		assert.equal(res.details.error, true, `timeoutMs=${bad} accepted`);
	}
});

test("the Other free-text prompt times out instead of blocking forever", { timeout: 10_000 }, async () => {
	const run = tool();
	const select = async (_q: string, items: string[]) => items[items.length - 1];
	const started = Date.now();
	const res = await run({ ...ask(["A", "B"]), timeoutMs: 1_000 }, { select, input: never });
	assert.ok(Date.now() - started < 5_000, "Other prompt never timed out");
	assert.deepEqual(payload(res), { timedOut: true, pick: null });
});

test("a (Recommended) the agent already appended is not rendered twice", { timeout: 10_000 }, async () => {
	const run = tool();
	let shown: string[] = [];
	const select = async (_q: string, items: string[]) => ((shown = items), items[0]);
	const res = await run(ask(["A (Recommended)", "B"]), { select, input: never });
	assert.equal(shown[0], "(Recommended) A");
	assert.equal(payload(res).pick, "A");
});

test("multiSelect returns only offered labels, and reports the rest as Other", { timeout: 10_000 }, async () => {
	const run = tool();
	const input = async () => "B, (Recommended) A,  Zed ";
	const res = await run(ask(["A", "B", "C"], { multiSelect: true }), { select: never, input });
	assert.deepEqual(payload(res), { timedOut: false, picks: ["B", "A"], other: ["Zed"] });
});

test("multiSelect row numbers select comma-bearing and duplicate labels", { timeout: 10_000 }, async () => {
	const run = tool();
	const options = [
		{ label: "Fast, cheap", id: "fc" },
		{ label: "Alpha", id: "a1" },
		{ label: "Alpha ", id: "a2" },
	];
	let prompt = "";
	const params = { questions: [{ question: "Which?", options, multiSelect: true, clarification: true }] };
	const byNumber = await run(params, {
		select: never,
		input: async (q: string) => ((prompt = q), "3, 1"),
	});
	assert.match(prompt, /1\) Fast, cheap; 2\) Alpha; 3\) Alpha \(2\)/);
	assert.deepEqual(payload(byNumber), {
		timedOut: false,
		picks: ["Alpha", "Fast, cheap"],
		other: [],
		pickIds: ["a2", "fc"],
	});
	// The comma-bearing label typed out is still the one option, not two Others.
	const byText = await run(params, { select: never, input: async () => "Fast, cheap" });
	assert.deepEqual(payload(byText), { timedOut: false, picks: ["Fast, cheap"], other: [], pickIds: ["fc"] });
	// A shared label typed as text selects neither row; it is reported, not guessed.
	const shared = await run(params, { select: never, input: async () => "Alpha, Zed" });
	assert.deepEqual(payload(shared), {
		timedOut: false,
		picks: [],
		other: ["Zed"],
		ambiguous: ["Alpha"],
		pickIds: [],
	});
	// The rendered ordinal row text resolves to its own row.
	const ordinal = await run(params, { select: never, input: async () => "Alpha (2)" });
	assert.deepEqual(payload(ordinal).pickIds, ["a2"]);
});

test("multiSelect compares long rendered rows untruncated", { timeout: 10_000 }, async () => {
	const run = tool();
	// Same 118-character label, different descriptions: each piece is within
	// the render limit, but truncating the whole row again made them equal.
	const long = "L".repeat(118);
	const options = [
		{ label: long, description: "first choice", id: "one" },
		{ label: long, description: "second choice", id: "two" },
	];
	const params = { questions: [{ question: "Which?", options, multiSelect: true, clarification: true }] };
	for (const [description, id] of [["first choice", "one"], ["second choice", "two"]]) {
		const res = payload(await run(params, { select: never, input: async () => `${long} — ${description}` }));
		assert.deepEqual(res.pickIds, [id]);
		assert.equal(res.ambiguous, undefined);
	}
});

test("multiSelect text naming one option by label and another by row is ambiguous", { timeout: 10_000 }, async () => {
	const run = tool();
	// Row 2 renders as "Alpha (2)"; option 3's own label is "Alpha (2)".
	const options = [
		{ label: "Alpha", id: "a1" },
		{ label: "Alpha", id: "a2" },
		{ label: "Alpha (2)", id: "a3" },
	];
	const params = { questions: [{ question: "Which?", options, multiSelect: true, clarification: true }] };
	const res = payload(await run(params, { select: never, input: async () => "Alpha (2)" }));
	assert.deepEqual(res.pickIds, []);
	assert.deepEqual(res.ambiguous, ["Alpha (2)"]);
	// Both readings agreeing still selects: option 3's own row text.
	const agreed = payload(await run(params, { select: never, input: async () => "Alpha (2) (2)" }));
	assert.deepEqual(agreed.pickIds, ["a3"]);
	// Its row number is never ambiguous.
	assert.deepEqual(payload(await run(params, { select: never, input: async () => "3" })).pickIds, ["a3"]);
	// The Other row number selects nothing in a multi-select answer.
	const otherRow = payload(await run(params, { select: never, input: async () => "4, 1" }));
	assert.deepEqual(otherRow.pickIds, ["a1"]);
});
