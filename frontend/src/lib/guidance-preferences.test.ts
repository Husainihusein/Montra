import { describe, expect, it, vi } from "vitest"

import {
  EXPAND_ALL_KEY,
  TECHNICAL_OPEN_KEY,
  readGuidancePreferences,
  saveExpandAll,
  saveTechnicalOpen,
} from "@/lib/guidance-preferences"

describe("guidance preferences", () => {
  it("default to collapsed", () => {
    expect(readGuidancePreferences()).toEqual({ expandAll: false, technicalOpen: false })
  })

  it("remember expand-all and technical evidence separately", () => {
    saveExpandAll(true)
    expect(readGuidancePreferences()).toEqual({ expandAll: true, technicalOpen: false })
    saveTechnicalOpen(true)
    saveExpandAll(false)
    expect(readGuidancePreferences()).toEqual({ expandAll: false, technicalOpen: true })
    expect([localStorage.getItem(EXPAND_ALL_KEY), localStorage.getItem(TECHNICAL_OPEN_KEY)]).toEqual(["false", "true"])
  })

  it("fall back to the defaults when storage is unavailable", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("denied")
    })
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("denied")
    })

    expect(() => saveExpandAll(true)).not.toThrow()
    expect(readGuidancePreferences()).toEqual({ expandAll: false, technicalOpen: false })
  })
})
