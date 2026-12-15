// Frozen verifier for Phase 13 (#43) pi extension adapter contract.
// Run: node --experimental-strip-types verification/phase13_pi.mjs
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import register from "../extensions/tiltrank.ts";

const failures = [];
function check(name, fn) {
	try {
		fn();
	} catch (err) {
		failures.push(`${name}: ${err?.message || err}`);
		console.log(`FAIL ${name}: ${err?.message || err}`);
	}
}
async function checkAsync(name, fn) {
	try {
		await fn();
	} catch (err) {
		failures.push(`${name}: ${err?.message || err}`);
		console.log(`FAIL ${name}: ${err?.message || err}`);
	}
}

function tool() {
	let registered;
	register({ registerTool: (t) => (registered = t), registerCommand: () => {} });
	return (params, ui, signal) => registered.execute("id", params, signal, undefined, { ui });
}
function payload(result) {
	return JSON.parse(result.content[0].text);
}
const never = (_q, _p, opts) =>
	opts?.signal?.aborted
		? Promise.reject(new Error("aborted"))
		: new Promise((_res, rej) =>
				opts?.signal?.addEventListener("abort", () => rej(new Error("aborted"))),
			);

function optionParams(opts, extra = {}, qextra = {}) {
	return {
		questions: [
			{
				question: "Which?",
				options: opts.map((o) => (typeof o === "string" ? { label: o } : o)),
				...qextra,
			},
		],
		...extra,
	};
}

await checkAsync("renders descriptions, returns opaque id and menu revision", async () => {
	const run = tool();
	let items;
	const options = [
		{ label: "Alpha", id: "id-a", description: "cost A and risk A" },
		{ label: "Beta", id: "id-b", description: "cost B and risk B" },
	];
	const res = await run(
		optionParams(options, {}, { revision: "rev-7" }),
		{
			select: async (_q, rows) => ((items = rows), rows.find((r) => r.includes("Alpha"))),
			input: never,
		},
	);
	const p = payload(res);
	assert.match(items.join(" | "), /cost A and risk A/);
	assert.match(items.join(" | "), /cost B and risk B/);
	assert.equal(p.pick, "Alpha");
	assert.equal(p.pickId, "id-a");
	assert.equal(p.revision, "rev-7");
});

await checkAsync("clarification carries no recommendation marker", async () => {
	const run = tool();
	let items;
	const res = await run(
		optionParams(
			[
				{ label: "Alpha", id: "id-a", description: "a" },
				{ label: "Beta", id: "id-b", description: "b" },
			],
			{},
			{ clarification: true },
		),
		{ select: async (_q, rows) => ((items = rows), rows[1]), input: never },
	);
	assert.equal(items.some((s) => s.includes("(Recommended)")), false);
	assert.equal(payload(res).pickId, "id-b");
});

await checkAsync("candidate literally named Other is not the free-text path", async () => {
	const run = tool();
	let inputCalled = false;
	const label = "Other (type your own)";
	// Clarification mode and no descriptions: the candidate's rendered row is
	// byte-identical to the default Other row, so the collision handling is
	// what keeps the two apart. With a description or a marker the rows would
	// differ anyway and the check would prove nothing.
	const options = [
		{ label: "Alpha", id: "o1" },
		{ label, id: "o2" },
	];
	const params = optionParams(options, {}, { clarification: true });
	let items;
	const res = await run(params, {
		select: async (_q, rows) => ((items = rows), rows[1]),
		input: async () => ((inputCalled = true), "should not be used"),
	});
	assert.equal(items[1], label, "candidate row must collide with the Other text");
	assert.equal(new Set(items).size, items.length);
	const p = payload(res);
	assert.equal(p.pick, label);
	assert.equal(p.pickId, "o2");
	assert.notEqual(p.source, "other");
	assert.equal(inputCalled, false);

	// The sentinel row, renamed around the collision, still opens free text.
	const sentinel = payload(
		await run(params, {
			select: async (_q, rows) => rows[rows.length - 1],
			input: async () => "my own",
		}),
	);
	assert.equal(sentinel.source, "other");
	assert.equal(sentinel.pick, "my own");
	assert.equal(sentinel.pickId, undefined);
});

await checkAsync("normal Other sentinel opens free-text input", async () => {
	const run = tool();
	let inputCalled = false;
	const res = await run(optionParams(["A", "B"]), {
		select: async (_q, items) => items[items.length - 1],
		input: async () => ((inputCalled = true), "custom pick"),
	});
	const p = payload(res);
	assert.equal(inputCalled, true);
	assert.equal(p.pick, "custom pick");
	assert.equal(p.source, "other");
});


await checkAsync("multiSelect carries opaque ids and revision for narrowing", async () => {
	const run = tool();
	const res = await run(
		optionParams(
			[
				{ label: "A", id: "id-a", description: "a" },
				{ label: "B", id: "id-b", description: "b" },
				{ label: "C", id: "id-c", description: "c" },
			],
			{},
			{ multiSelect: true, revision: "rev-9" },
		),
		{ select: never, input: async () => "B, A" },
	);
	const p = payload(res);
	assert.equal(p.timedOut, false);
	assert.deepEqual(p.picks, ["B", "A"]);
	assert.deepEqual(p.pickIds, ["id-b", "id-a"]);
	assert.equal(p.revision, "rev-9");
});

await checkAsync("parent abort, timer expiry, decline and UI error are distinct", async () => {
	const run = tool();
	const controller = new AbortController();
	controller.abort();
	const aborted = payload(
		await run(
			optionParams(["A", "B"]),
			{ select: never, input: never },
			controller.signal,
		),
	);
	assert.equal(aborted.timedOut, false);
	assert.equal(aborted.cancelled, true);
	assert.equal(aborted.reason, "parent_abort");
	assert.equal(aborted.pick, null);

	const timed = payload(
		await run(optionParams(["A", "B"], { timeoutMs: 30 }), {
			select: never,
			input: never,
		}),
	);
	assert.deepEqual(timed, { timedOut: true, pick: null });

	const declined = payload(
		await run(optionParams(["A", "B"]), {
			select: async () => undefined,
			input: never,
		}),
	);
	assert.equal(declined.timedOut, false);
	assert.equal(declined.cancelled, true);
	assert.equal(declined.reason, "declined");
	assert.equal(declined.pick, null);

	const uiError = payload(
		await run(optionParams(["A", "B"]), {
			select: async () => {
				throw new Error("ui exploded");
			},
			input: never,
		}),
	);
	assert.equal(uiError.timedOut, false);
	assert.equal(uiError.error, true);
	assert.equal(uiError.reason, "ui_error");
	assert.equal(uiError.pick, null);
});

await checkAsync("duplicate labels after normalization keep distinct ids", async () => {
	const run = tool();
	// Clarification mode and no descriptions: both rows render as "A" before
	// the ordinal, so only the collision handling tells them apart.
	const options = [
		{ label: "A ", id: "o1" },
		{ label: "A", id: "o2" },
	];
	const params = optionParams(options, {}, { clarification: true });
	for (const [row, id] of [
		[0, "o1"],
		[1, "o2"],
	]) {
		let items;
		const res = await run(params, {
			select: async (_q, rows) => ((items = rows), rows[row]),
			input: never,
		});
		assert.equal(new Set(items).size, items.length);
		assert.deepEqual(items.slice(0, 2), ["A", "A (2)"]);
		const p = payload(res);
		assert.equal(p.pick, "A");
		assert.equal(p.pickId, id);
		assert.notEqual(p.source, "other");
	}
});

await checkAsync("multiSelect keeps comma-bearing and duplicate-label rows selectable", async () => {
	const run = tool();
	const options = [
		{ label: "Fast, cheap", id: "fc" },
		{ label: "A ", id: "o1" },
		{ label: "A", id: "o2" },
	];
	const params = optionParams(options, {}, { multiSelect: true, clarification: true });
	const p = payload(await run(params, { select: never, input: async () => "1, 3, 2" }));
	assert.deepEqual(p.picks, ["Fast, cheap", "A", "A"]);
	assert.deepEqual(p.pickIds, ["fc", "o2", "o1"]);
	assert.deepEqual(p.other, []);
	const typed = payload(await run(params, { select: never, input: async () => "Fast, cheap, A" }));
	assert.deepEqual(typed.pickIds, ["fc"]);
	assert.deepEqual(typed.ambiguous, ["A"]);
	assert.deepEqual(typed.other, []);
});

await checkAsync("multiSelect typed text: untruncated rows, label/row disagreement is ambiguous", async () => {
	const run = tool();
	const long = "L".repeat(118);
	const longParams = optionParams(
		[
			{ label: long, description: "first", id: "one" },
			{ label: long, description: "second", id: "two" },
		],
		{},
		{ multiSelect: true, clarification: true },
	);
	const second = payload(await run(longParams, { select: never, input: async () => `${long} — second` }));
	assert.deepEqual(second.pickIds, ["two"]);
	assert.equal(second.ambiguous, undefined);
	const clash = optionParams(
		[
			{ label: "A", id: "x1" },
			{ label: "A", id: "x2" },
			{ label: "A (2)", id: "x3" },
		],
		{},
		{ multiSelect: true, clarification: true },
	);
	const split = payload(await run(clash, { select: never, input: async () => "A (2)" }));
	assert.deepEqual(split.pickIds, []);
	assert.deepEqual(split.ambiguous, ["A (2)"]);
	assert.deepEqual(payload(await run(clash, { select: never, input: async () => "3" })).pickIds, ["x3"]);
});

await checkAsync("keyboard/index selection round-trips every option", async () => {
	for (let idx = 0; idx < 4; idx++) {
		const run = tool();
		const options = ["A", "B", "C", "D"].map((l) => ({ label: l, id: `id-${l}` }));
		const res = await run(optionParams(options), {
			select: async (_q, items) => items[idx],
			input: never,
		});
		const p = payload(res);
		assert.equal(p.pick, options[idx].label);
		assert.equal(p.pickId, options[idx].id);
	}
});

await checkAsync("missing response never becomes consent", async () => {
	const run = tool();
	const res = payload(
		await run(optionParams([{ label: "A", id: "o1" }]), {
			select: async () => undefined,
			input: never,
		}),
	);
	assert.equal(res.pick, null);
	assert.equal(res.timedOut, false);
});

if (failures.length) {
	console.log(`\nphase13 pi verifier: ${failures.length} failed`);
	process.exit(1);
}
console.log("\nphase13 pi verifier: all checks passed");
