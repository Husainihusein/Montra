/**
 * The two remembered Guided Investigation preferences (approved scope): whether every stage
 * opens expanded, and whether technical evidence opens expanded. Nothing else is remembered;
 * individual stages reset when another finding is shown.
 */
export const EXPAND_ALL_KEY = "montra-guidance-expand-all"
export const TECHNICAL_OPEN_KEY = "montra-guidance-technical-open"

export interface GuidancePreferences {
  expandAll: boolean
  technicalOpen: boolean
}

function read(key: string): boolean {
  try {
    return localStorage.getItem(key) === "true"
  } catch {
    // localStorage can be unavailable (e.g. some privacy modes): use the defaults.
    return false
  }
}

function write(key: string, value: boolean): void {
  try {
    localStorage.setItem(key, String(value))
  } catch {
    // Not remembered, but the page still works.
  }
}

export function readGuidancePreferences(): GuidancePreferences {
  return { expandAll: read(EXPAND_ALL_KEY), technicalOpen: read(TECHNICAL_OPEN_KEY) }
}

export function saveExpandAll(value: boolean): void {
  write(EXPAND_ALL_KEY, value)
}

export function saveTechnicalOpen(value: boolean): void {
  write(TECHNICAL_OPEN_KEY, value)
}
