import { followSystemTheme } from "@/lib/theme";
import { FIELDS, parseSettings, problems, type SettingProblem, type Settings } from "@/lib/settings";
import { loadSettings, saveSettings } from "@/lib/settings-store";

followSystemTheme(document);

const MESSAGES: Record<SettingProblem, string> = {
  missing: "Needed before the extension can save an update.",
  "not-an-anthropic-key": "This doesn't look like an Anthropic key: those start with sk-ant-.",
  "not-a-web-address": "Give a full web address, starting with https:// or http://.",
  "not-an-email": "This doesn't look like an email address.",
  "not-a-folder-name": "Use lowercase letters, digits, dots, hyphens or underscores, starting with a letter or digit.",
};
const KEYS: (keyof Settings)[] = ["anthropicKey"];

const form = document.querySelector<HTMLFormElement>("#settings")!;
const saved = document.querySelector<HTMLParagraphElement>("#saved")!;
const show = document.querySelector<HTMLInputElement>("#show")!;
const input = (field: keyof Settings) => document.querySelector<HTMLInputElement>(`#${field}`)!;

function showProblems(settings: Settings): void {
  const found = problems(settings);
  for (const field of FIELDS) {
    const problem = found[field];
    document.querySelector(`#${field}-error`)!.textContent = problem ? MESSAGES[problem] : "";
    input(field).setAttribute("aria-invalid", String(problem !== undefined));
  }
}

const settings = await loadSettings();
for (const field of FIELDS) input(field).value = settings[field];
showProblems(settings);

show.addEventListener("change", () => {
  for (const field of KEYS) input(field).type = show.checked ? "text" : "password";
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const next = parseSettings(Object.fromEntries(FIELDS.map((field) => [field, input(field).value])));
  await saveSettings(next);
  showProblems(next);
  saved.textContent = `Saved at ${new Date().toLocaleTimeString()}.`;
});

