import type { AppearancePreferences, MotionPreference, ThemePreference } from "../appearance";
import { Dialog } from "./Dialog";

interface SettingsDialogProps {
  open: boolean;
  preferences: AppearancePreferences;
  onChange: (preferences: AppearancePreferences) => void;
  onClose: () => void;
}

const THEME_OPTIONS: { value: ThemePreference; label: string; hint: string }[] = [
  { value: "system", label: "跟随系统", hint: "与设备外观保持一致" },
  { value: "light", label: "浅色", hint: "始终使用浅色界面" },
  { value: "dark", label: "深色", hint: "始终使用深色界面" },
];

const MOTION_OPTIONS: { value: MotionPreference; label: string; hint: string }[] = [
  { value: "system", label: "跟随系统", hint: "遵循设备自带的减少动效设置" },
  { value: "reduced", label: "减少动效", hint: "关闭界面过渡与动画" },
];

export function SettingsDialog({
  open,
  preferences,
  onChange,
  onClose,
}: SettingsDialogProps) {
  return (
    <Dialog
      open={open}
      title="设置"
      description="外观与动效只保存在当前浏览器，不会写入学习空间数据。"
      onClose={onClose}
    >
      <fieldset className="settings-fieldset">
        <legend>外观主题</legend>
        <div className="settings-options">
          {THEME_OPTIONS.map((option, index) => (
            <label
              key={option.value}
              className={`settings-option${preferences.theme === option.value ? " settings-option--active" : ""}`}
            >
              <input
                type="radio"
                name="theme-preference"
                value={option.value}
                checked={preferences.theme === option.value}
                onChange={() => onChange({ ...preferences, theme: option.value })}
                data-autofocus={index === 0 ? true : undefined}
              />
              <strong>{option.label}</strong>
              <span>{option.hint}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset className="settings-fieldset">
        <legend>界面动效</legend>
        <div className="settings-options">
          {MOTION_OPTIONS.map((option) => (
            <label
              key={option.value}
              className={`settings-option${preferences.motion === option.value ? " settings-option--active" : ""}`}
            >
              <input
                type="radio"
                name="motion-preference"
                value={option.value}
                checked={preferences.motion === option.value}
                onChange={() => onChange({ ...preferences, motion: option.value })}
              />
              <strong>{option.label}</strong>
              <span>{option.hint}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="dialog-actions">
        <button type="button" className="button button--primary" onClick={onClose}>
          完成
        </button>
      </div>
    </Dialog>
  );
}
