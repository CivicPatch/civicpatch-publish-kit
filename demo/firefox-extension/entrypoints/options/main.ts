import { followSystemTheme } from "@/lib/theme";
import { FIELDS, parseSettings, problems, type SettingProblem, type Settings } from "@/lib/settings";
import { loadSettings, saveSettings } from "@/lib/settings-store";
import { GITHUB_APP_CLIENT_ID } from "@/lib/github-app";
import { allowGitHubSignIn, githubToken, signedInAs, signOut, startSignIn, waitForApproval } from "@/lib/github-signin";

followSystemTheme(document);

const MESSAGES: Record<SettingProblem, string> = {
  missing: "Needed before the extension can propose an update.",
  "not-an-anthropic-key": "This doesn't look like an Anthropic key: those start with sk-ant-.",
  "not-a-web-address": "Give a full web address, starting with https:// or http://.",
  "not-an-email": "This doesn't look like an email address.",
  "not-a-repo": "Give the owner and the name, as owner/name.",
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

const signin = document.querySelector<HTMLButtonElement>("#signin")!;
const signout = document.querySelector<HTMLButtonElement>("#signout")!;
const signinStatus = document.querySelector<HTMLParagraphElement>("#signin-status")!;
const signinCode = document.querySelector<HTMLParagraphElement>("#signin-code")!;

async function showSignIn(): Promise<void> {
  signinCode.hidden = true;
  if (GITHUB_APP_CLIENT_ID === "") {
    signin.disabled = true;
    signinStatus.textContent = "Sign-in isn't set up in this build: its GitHub App has no client ID yet (lib/github-app.ts).";
    return;
  }
  const token = await githubToken();
  const login = token ? await signedInAs(token) : null;
  signinStatus.textContent = login ? `Signed in as ${login}.` : token ? "Signed in." : "Not signed in.";
  signin.hidden = token !== null;
  signout.hidden = token === null;
}

signin.addEventListener("click", async () => {
  // The permission request must come straight from the click, before any other await.
  if (!(await allowGitHubSignIn())) {
    signinStatus.textContent = "Signing in needs permission to reach github.com's sign-in page.";
    return;
  }
  signin.disabled = true;
  const code = await startSignIn();
  if ("error" in code) {
    signinStatus.textContent = `GitHub refused to start the sign-in: ${code.error}.`;
    signin.disabled = false;
    return;
  }
  const link = document.querySelector<HTMLAnchorElement>("#signin-link")!;
  link.href = link.textContent = code.verificationUri;
  document.querySelector("#signin-user-code")!.textContent = code.userCode;
  signinCode.hidden = false;
  signinStatus.textContent = "Waiting for you to approve it on GitHub…";
  const outcome = await waitForApproval(code);
  signin.disabled = false;
  if (outcome.kind === "signed-in") return showSignIn();
  signinCode.hidden = true;
  signinStatus.textContent = outcome.kind === "failed" || outcome.kind === "start-again" ? `Not signed in: ${outcome.reason}.` : "Not signed in.";
});

signout.addEventListener("click", async () => {
  await signOut();
  await showSignIn();
});

await showSignIn();
