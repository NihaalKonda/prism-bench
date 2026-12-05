import type { CupKey, CupState } from "./types"

/** Visual layout: rows top to bottom, as seen by the overhead camera (robot at the bottom). */
export const CUP_LAYOUT: CupKey[][] = [
  ["(0,0)", "(1,0)"],
  ["(0,1)", "(1,1)"],
]

/** The letters the operator and the VLM use for each cup (matches trajectories/A_to_B etc.). */
export const CUP_LETTERS: Record<CupKey, string> = { "(0,0)": "A", "(1,0)": "B", "(0,1)": "C", "(1,1)": "D" }

export const CUP_NAMES: Record<CupKey, string> = {
  "(0,0)": "Cup A · top left",
  "(1,0)": "Cup B · top right",
  "(0,1)": "Cup C · bottom left",
  "(1,1)": "Cup D · bottom right",
}

export const CUP_OPTIONS: { value: string; label: string; color: string | null }[] = [
  { value: "empty", label: "Empty", color: null },
  { value: "clear water", label: "Clear water", color: "#cfe3ee" },
  { value: "red", label: "Red", color: "#dc2626" },
  { value: "blue", label: "Blue", color: "#2563eb" },
  { value: "green", label: "Green", color: "#16a34a" },
  { value: "yellow", label: "Yellow", color: "#eab308" },
  { value: "purple", label: "Purple", color: "#7e22ce" },
  { value: "orange", label: "Orange", color: "#ea580c" },
  { value: "brown", label: "Brown", color: "#7c4a21" },
  { value: "black", label: "Black", color: "#18181b" },
]

const COLOR_WORDS: [RegExp, string][] = [
  [/\b(purple|violet|magenta)\b/, "purple"],
  [/\borange\b/, "orange"],
  [/\bbrown\b/, "brown"],
  [/\bblack\b/, "black"],
  [/\b(green|teal|lime)\b/, "green"],
  [/\byellow\b/, "yellow"],
  [/\bred\b/, "red"],
  [/\bblue\b/, "blue"],
]

/** Reduces free text ("red water", "light purple") to a comparable label. Display only, not the eval. */
export function canonicalCup(text: string | null | undefined): string | null {
  if (!text) return null
  const t = text.toLowerCase()
  if (/\bempty\b/.test(t)) return "empty"
  for (const [re, name] of COLOR_WORDS) if (re.test(t)) return name
  if (/\b(clear|water)\b/.test(t)) return "clear water"
  return t.trim()
}

export function cupColor(text: string | null | undefined): string | null {
  const c = canonicalCup(text)
  if (c === null || c === "empty") return null
  return CUP_OPTIONS.find((o) => o.value === c)?.color ?? "#737373"
}

export const isDiluted = (text: string | null | undefined) => !!text && /\b(light|pale|diluted)\b/i.test(text)

export function cupsDiffer(a: string | undefined, b: string | undefined) {
  return !!a && !!b && canonicalCup(a) !== canonicalCup(b)
}

export const hasAnyCup = (state: CupState | null | undefined) => !!state && Object.values(state).some(Boolean)
