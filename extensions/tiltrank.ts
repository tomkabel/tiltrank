/**
 * tiltrank extension for pi (earendil-works/pi-mono coding agent).
 *
 * Provides the interactive ask surface the tiltrank skill needs:
 *
 * - `tiltrank` tool: same JSON shape as Claude Code's AskUserQuestion
 *   (questions[] with label/description/multiSelect), rendered through
 *   ctx.ui. The recommended option goes FIRST in the list; the extension
 *   prefixes its label with "(Recommended)" per the cross-harness
 *   convention. "Other" is always offered, with a free-text input path —
 *   the un-scored-candidate escape hatch in step 5 of the skill.
 * - `/panel` command: deterministic opt-in to escalation. Sends a user
 *   message that names the request as a panel request, so it arrives in
 *   the conversation as a normal user message the skill can recognize.
 *
 * Timeout policy mirrors the skill's SKILL.md "When the ask times out":
 * the tool auto-cancels after timeoutMs (default 120s) and returns
 * `{"timedOut": true, "pick": null}` so the agent logs
 * `pick: null, timed_out: true` and either blocks (interactive) or
 * proceeds with the recommendation saying no user answer existed
 * (explicitly autonomous runs only).
 *
 * The extension is rendering + returning the pick ONLY. All scoring,
 * gating, ranking, and the audit log live in rubric.py — never duplicate
 * logic here (the extension runs with full system permissions; keeping it
 * dumb is the containment).
 */

import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

const DEFAULT_TIMEOUT_MS = 120_000;
const MAX_TIMEOUT_MS = 3_600_000; // setTimeout overflows past 2**31-1 and fires at once
const MAX_LABEL_LEN = 120;
const RECOMMENDED = "(Recommended)";
const OTHER = "Other (type your own)";
// Used only when a real candidate's rendered row collides with OTHER: that
// candidate is an ordinary option with its own id, while this row opens the
// free-text input.
const OTHER_SENTINEL = "Other (write your own answer)";
// Mirrors rubric.py sanitise_label. Scoring stays in the script; this only
// stops a label or an Other answer from carrying newlines or bidi into the
// next prompt before that re-score.
const CONTROL_RE =
	/[\u0000-\u001f\u007f-\u009f\u00a0\u00ad\u200b-\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]/g;

/** Sanitised like a label, but never truncated: for comparing typed text. */
function normaliseText(raw: string): string {
	return raw.normalize("NFC").replace(CONTROL_RE, " ").replace(/\s+/g, " ").trim();
}

function stripMarker(text: string): string {
	let label = text;
	if (label.startsWith(RECOMMENDED)) label = label.slice(RECOMMENDED.length);
	if (label.endsWith(RECOMMENDED)) label = label.slice(0, -RECOMMENDED.length);
	return label.trim();
}

export function sanitiseLabel(raw: string): string {
	const text = normaliseText(raw);
	// Code points, as Python counts them: .length and .slice split surrogate pairs.
	const chars = Array.from(text);
	if (chars.length <= MAX_LABEL_LEN) return text;
	return chars.slice(0, MAX_LABEL_LEN - 1).join("").trimEnd() + "…";
}

/** The label as scored: sanitised, and without a marker the agent already added. */
function bareLabel(raw: string): string {
	return stripMarker(sanitiseLabel(raw));
}

/**
 * Typed or rendered text as it is compared: normalised and marker-free, but
 * not truncated again. Each label and description is already cut to
 * MAX_LABEL_LEN when the row is rendered; truncating the whole row (or a long
 * typed answer) a second time made two different long rows compare equal.
 */
function comparable(raw: string): string {
	return stripMarker(normaliseText(raw));
}

function reply(body: object, details: object = body) {
	return { content: [{ type: "text" as const, text: JSON.stringify(body) }], details };
}

function error(message: string) {
	return reply({ error: message }, { error: true });
}

interface OptionItem {
	label: string;
	id?: string;
	description?: string;
}

interface QuestionItem {
	question: string;
	options: OptionItem[];
	multiSelect?: boolean;
	revision?: string;
	clarification?: boolean;
}

interface RenderedRow {
	text: string;
	/** Index into options[], or null for the free-text Other sentinel. */
	index: number | null;
}

function descriptionText(raw: unknown): string {
	return typeof raw === "string" ? sanitiseLabel(raw) : "";
}

function renderRows(question: QuestionItem): RenderedRow[] {
	const rows: RenderedRow[] = [];
	const used = new Set<string>();
	question.options.forEach((option, index) => {
		const label = bareLabel(option.label);
		const description = descriptionText(option.description);
		const marker = question.clarification ? "" : index === 0 ? `${RECOMMENDED} ` : "";
		let text = `${marker}${label}`;
		if (description) text += ` — ${description}`;
		// The select widget receives strings only, so duplicate rows after
		// normalisation get a visible ordinal. The row still maps back to the
		// exact option, and the returned pick stays the bare sanitised label.
		let ordinal = 2;
		while (used.has(text)) text = `${text} (${ordinal++})`;
		used.add(text);
		rows.push({ text, index });
	});
	let sentinel = used.has(OTHER) ? OTHER_SENTINEL : OTHER;
	let ordinal = 2;
	while (used.has(sentinel)) sentinel = `${OTHER_SENTINEL} (${ordinal++})`;
	rows.push({ text: sentinel, index: null });
	return rows;
}

interface MultiSelectAnswer {
	/** Option indexes in answer order, each at most once. */
	selected: number[];
	/** Free text that names no offered row: unscored, never a pick. */
	other: string[];
	/** Text that names more than one row; needs a row number instead. */
	ambiguous: string[];
}

/**
 * Map a comma-separated multi-select answer back to option rows.
 *
 * A token that is a row number (1-based, as rendered) selects that row.
 * Otherwise the longest run of comma-joined tokens that equals exactly one
 * option's label (or its rendered row text) selects it, so `Fast, cheap`
 * typed out still selects the one option it names. Text matching several
 * rows is reported as ambiguous instead of resolving to the first, and so is
 * text whose label reading and rendered-row reading name different options.
 * The Other row has no meaning in a multi-select answer and selects nothing.
 */
function parseMultiSelect(
	answer: string,
	question: QuestionItem,
	rows: RenderedRow[],
): MultiSelectAnswer {
	const parts = answer.split(",");
	const labels = question.options.map((o) => bareLabel(o.label));
	const rowTexts = rows.map((r) => comparable(r.text));
	const selected: number[] = [];
	const other: string[] = [];
	const ambiguous: string[] = [];
	const select = (index: number) => {
		if (!selected.includes(index)) selected.push(index);
	};
	const matches = (text: string): number[] => {
		const byLabel = labels.flatMap((l, i) => (l === text ? [i] : []));
		const byRow = rows.flatMap((r, n) =>
			rowTexts[n] === text && r.index !== null ? [r.index] : [],
		);
		// Both readings agree (or only one applies): that is the answer. When
		// the label names one option and the rendered row another, the text
		// is ambiguous and the user is asked for the row number.
		return [...new Set([...byLabel, ...byRow])];
	};
	let i = 0;
	while (i < parts.length) {
		const token = comparable(parts[i]);
		if (token === "") {
			i++;
			continue;
		}
		if (/^\d+$/.test(token)) {
			const n = Number(token);
			if (n >= 1 && n <= rows.length) {
				const index = rows[n - 1].index;
				if (index !== null) select(index);
				i++;
				continue;
			}
		}
		let consumed = 0;
		for (let j = parts.length; j > i; j--) {
			const text = comparable(parts.slice(i, j).join(","));
			const hit = matches(text);
			if (hit.length === 1) select(hit[0]);
			else if (hit.length > 1) {
				const shown = sanitiseLabel(text);
				if (!ambiguous.includes(shown)) ambiguous.push(shown);
			} else continue;
			consumed = j - i;
			break;
		}
		if (consumed === 0) {
			// Returned text is cut to the label limit like any other label.
			const shown = bareLabel(parts[i]);
			if (!other.includes(shown)) other.push(shown);
			consumed = 1;
		}
		i += consumed;
	}
	return { selected, other, ambiguous };
}

export default function (pi: ExtensionAPI) {
	pi.registerTool({
		name: "tiltrank",
		label: "Tiltrank Ask",
		description:
			"Ask the user to choose between options. Use when a scored rubric " +
			"produced a ranked shortlist and the user must make the final pick. " +
			"First option is the recommended one. An Other/free-text path is " +
			"always available. One question, at most 4 options.",
		parameters: Type.Object({
			questions: Type.Array(
				Type.Object({
					question: Type.String({
						description: "Question text; may include runner-up steelman, exclusions, disclosures",
					}),
					options: Type.Array(
						Type.Object({
							label: Type.String({ description: "Short option label, no numbers" }),
							id: Type.Optional(
								Type.String({
									description: "Opaque option id from the rubric; returned as pickId",
								}),
							),
							description: Type.Optional(
								Type.String({
									description: "Band + one real tradeoff clause. No numbers.",
								}),
							),
						}),
						{ maxItems: 4 },
					),
					multiSelect: Type.Optional(Type.Boolean()),
					revision: Type.Optional(
						Type.String({
							description: "Menu revision this ask was rendered from; echoed as revision",
						}),
					),
					clarification: Type.Optional(
						Type.Boolean({
							description: "Clarifying question: no (Recommended) marker on any row",
						}),
					),
				}),
				{ maxItems: 1 },
			),
			timeoutMs: Type.Optional(
				Type.Number({ description: "Ask timeout in ms; default 120000. On timeout returns timedOut." }),
			),
		}),
		async execute(_toolCallId, params, signal, _onUpdate, ctx) {
			const timeoutMs = params.timeoutMs ?? DEFAULT_TIMEOUT_MS;
			if (!Number.isFinite(timeoutMs) || timeoutMs <= 0 || timeoutMs > MAX_TIMEOUT_MS) {
				return error(`timeoutMs must be a number in (0, ${MAX_TIMEOUT_MS}], got ${timeoutMs}`);
			}
			const q: QuestionItem | undefined = params.questions[0];
			if (!q) return error("questions[0] required");
			if (q.options.length === 0) return error("at least one option required");

			const offered = q.options.map((o) => bareLabel(o.label));
			if (offered.some((l) => l === "")) {
				return error("option labels must be non-empty");
			}

			// A parent abort that already happened never becomes a timeout.
			if (signal?.aborted) {
				return reply({
					timedOut: false,
					cancelled: true,
					reason: "parent_abort",
					pick: null,
				});
			}

			// One deadline for the whole ask, including the Other free-text step:
			// a second prompt without it could block the agent forever.
			// A ref'd timer, not AbortSignal.timeout(): that one is unref'd, so a
			// host (or test runner) with nothing else pending exits before it fires.
			const timer = new AbortController();
			const handle = setTimeout(() => timer.abort(), timeoutMs);
			const deadline = signal
				? AbortSignal.any([timer.signal, signal])
				: timer.signal;

			type Attempt<T> = { ok: true; value: T | undefined } | { ok: false };
			// Race the dialog against the deadline even if the UI ignores the
			// signal: no prompt is allowed to leave a hanging promise behind.
			const attempt = async <T,>(
				fn: () => Promise<T | undefined>,
			): Promise<Attempt<T>> => {
				try {
					const value = await Promise.race([
						fn(),
						new Promise<undefined>((resolve) => {
							if (deadline.aborted) resolve(undefined);
							else
								deadline.addEventListener("abort", () => resolve(undefined), {
									once: true,
								});
						}),
					]);
					return { ok: true, value };
				} catch {
					return { ok: false };
				}
			};
			const abortReply = () =>
				reply({
					timedOut: false,
					cancelled: true,
					reason: "parent_abort",
					pick: null,
				});
			const expiredReply = () => reply({ timedOut: true, pick: null });
			const declinedReply = () =>
				reply({
					timedOut: false,
					cancelled: true,
					reason: "declined",
					pick: null,
				});
			const uiErrorReply = () =>
				reply({ timedOut: false, error: true, reason: "ui_error", pick: null });
			/** Parent abort, expiry and a thrown UI error are distinct outcomes. */
			const settled = (result: Attempt<unknown>) => {
				if (signal?.aborted) return abortReply();
				if (timer.signal.aborted) return expiredReply();
				if (!result.ok) return uiErrorReply();
				return undefined;
			};

			try {
				if (q.multiSelect) {
					// ctx.ui.select is single-choice; multiSelect falls back to a
					// free-text ask over numbered rows. The row number is the
					// selection token, so a label containing a comma ("Fast, cheap")
					// and two rows sharing a label stay individually selectable.
					const rows = renderRows(q).filter((r) => r.index !== null);
					const menu = rows.map((r, n) => `${n + 1}) ${r.text}`).join("; ");
					const raw = await attempt(() =>
						ctx.ui.input(
							`${q.question} — pick any of: ${menu} (row numbers, comma-separated)`,
							"your picks",
							{ signal: deadline },
						),
					);
					const early = settled(raw);
					if (early) return early;
					if (!raw.ok || raw.value === undefined) return declinedReply();
					const { selected, other, ambiguous } = parseMultiSelect(raw.value, q, rows);
					if (selected.length === 0 && other.length === 0 && ambiguous.length === 0) {
						return declinedReply();
					}
					const picks = selected.map((i) => bareLabel(q.options[i].label));
					// Without ids this is exactly {timedOut, picks, other}; with ids,
					// add a pickIds array aligned with picks, one per selected row.
					// A label typed as text that names several rows selects none of
					// them and comes back as `ambiguous`: the agent re-asks by row
					// number rather than guess which one was meant. Echo the menu
					// revision so the record can be compared with the offered menu.
					const body: Record<string, unknown> = { timedOut: false, picks, other };
					if (ambiguous.length > 0) body.ambiguous = ambiguous;
					const hasIds = q.options.some((o) => typeof o.id === "string" && o.id.trim());
					if (hasIds) {
						body.pickIds = selected.map((i) => {
							const id = q.options[i].id;
							return typeof id === "string" && id.trim() ? id : null;
						});
					}
					if (typeof q.revision === "string") body.revision = q.revision;
					return reply(body);
				}

				const rows = renderRows(q);
				const choice = await attempt(() =>
					ctx.ui.select(
						q.question,
						rows.map((r) => r.text),
						{ signal: deadline },
					),
				);
				const early = settled(choice);
				if (early) return early;
				// Esc, a dismissed dialog and any missing response are a decline,
				// never consent and never an expiry.
				if (!choice.ok || choice.value === undefined) return declinedReply();
				const row = rows.find((r) => r.text === choice.value);
				if (!row) return declinedReply();

				if (row.index === null) {
					const own = await attempt(() =>
						ctx.ui.input("Your own choice:", "free text", { signal: deadline }),
					);
					const late = settled(own);
					if (late) return late;
					if (!own.ok || own.value === undefined) return declinedReply();
					const ownLabel = sanitiseLabel(own.value);
					if (ownLabel === "") return declinedReply();
					const body: Record<string, unknown> = {
						timedOut: false,
						pick: ownLabel,
						source: "other",
					};
					if (typeof q.revision === "string") body.revision = q.revision;
					return reply(body);
				}

				// A candidate literally named Other is an ordinary row with its
				// own id; only the sentinel row above opens free-text input.
				const option = q.options[row.index];
				const body: Record<string, unknown> = {
					timedOut: false,
					pick: bareLabel(option.label),
				};
				if (typeof option.id === "string" && option.id.trim()) {
					body.pickId = option.id;
				}
				if (typeof q.revision === "string") body.revision = q.revision;
				return reply(body);
			} finally {
				clearTimeout(handle);
			}
		},
	});

	pi.registerCommand("panel", {
		description:
			"Force panel escalation for the current decision request (deterministic opt-in)",
		handler: async (args, ctx) => {
			const text = args.trim();
			if (ctx.isIdle()) {
				pi.sendUserMessage(
					text
						? `/panel ${text}`
						: "/panel — please escalate this decision to a panel review",
				);
			} else {
				pi.sendUserMessage(
					text ? `/panel ${text}` : "/panel — please escalate this decision to a panel review",
					{ deliverAs: "followUp" },
				);
			}
		},
	});
}
