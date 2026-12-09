/** The real GitHub behind `propose`: one fetch per call. GitHub's API allows cross-origin calls, so no host permission. */
import { API, requestInit, type GitHubCall } from "./github-request";
import type { Answer, Send } from "./propose";

export function githubSender(token: string): Send {
  return async (call: GitHubCall): Promise<Answer> => {
    const response = await fetch(API + call.path, requestInit(call, token));
    const text = await response.text();
    let json: unknown = null;
    try {
      json = text === "" ? null : JSON.parse(text);
    } catch {
      json = { message: text.slice(0, 200) };
    }
    return { status: response.status, json };
  };
}
