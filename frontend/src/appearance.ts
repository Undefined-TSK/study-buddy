export type ThemePreference = "system" | "light" | "dark";
export type MotionPreference = "system" | "reduced";

export interface AppearancePreferences {
  theme: ThemePreference;
  motion: MotionPreference;
}

export const DEFAULT_APPEARANCE: AppearancePreferences = {
  theme: "system",
  motion: "system",
};

const STORAGE_KEY = "study-buddy:appearance";
const THEMES: ThemePreference[] = ["system", "light", "dark"];
const MOTIONS: MotionPreference[] = ["system", "reduced"];

function isTheme(value: unknown): value is ThemePreference {
  return typeof value === "string" && THEMES.includes(value as ThemePreference);
}

function isMotion(value: unknown): value is MotionPreference {
  return typeof value === "string" && MOTIONS.includes(value as MotionPreference);
}

export function readAppearance(): AppearancePreferences {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_APPEARANCE;
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return DEFAULT_APPEARANCE;
    const record = parsed as Record<string, unknown>;
    return {
      theme: isTheme(record.theme) ? record.theme : DEFAULT_APPEARANCE.theme,
      motion: isMotion(record.motion) ? record.motion : DEFAULT_APPEARANCE.motion,
    };
  } catch {
    return DEFAULT_APPEARANCE;
  }
}

export function writeAppearance(preferences: AppearancePreferences): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(preferences));
  } catch (error) {
    console.warn("无法保存外观设置，刷新后可能恢复默认。", error);
  }
}

export function applyAppearance(preferences: AppearancePreferences): void {
  const root = document.documentElement;
  root.dataset.theme = preferences.theme;
  root.dataset.motion = preferences.motion;
}
