/** The one LLM call: the picked Markdown to Claude, its answer back as typed data. */
import Anthropic from "@anthropic-ai/sdk";
import { betaZodOutputFormat } from "@anthropic-ai/sdk/helpers/beta/zod";
import { Extraction, SYSTEM_PROMPT, userMessage } from "./extract";
import type { Pick } from "./pick";

export const MODEL = "claude-opus-5-5";

export type ExtractOutcome =
  | { kind: "ok"; extraction: Extraction; model: string }
  | { kind: "refused"; explanation: string }
  | { kind: "failed"; message: string };

export async function extract(apiKey: string, pick: Pick, markdown: string, system: string = SYSTEM_PROMPT): Promise<ExtractOutcome> {
  // The person's own key, in their own browser: the SDK refuses browser use unless told this is intended.
  const client = new Anthropic({ apiKey, dangerouslyAllowBrowser: true });
  try {
    const response = await client.beta.messages.parse({
      model: MODEL,
      max_tokens: 16000,
      // On a policy decline, the API retries on its default fallback model within the same call.
      betas: ["server-side-fallback-2026-07-01"],
      fallbacks: "default",
      output_config: { effort: "medium", format: betaZodOutputFormat(Extraction) },
      system,
      messages: [{ role: "user", content: userMessage(pick, markdown) }],
    });
    if (response.stop_reason === "refusal") {
      return { kind: "refused", explanation: response.stop_details?.explanation ?? "Claude declined this page." };
    }
    if (response.stop_reason === "max_tokens" || response.parsed_output == null) {
      return { kind: "failed", message: "Claude's answer was cut off or didn't match the format. Try picking a smaller part of the page." };
    }
    return { kind: "ok", extraction: response.parsed_output, model: response.model };
  } catch (error) {
    if (error instanceof Anthropic.AuthenticationError) return { kind: "failed", message: "Anthropic didn't accept the API key. Check it in Settings." };
    if (error instanceof Anthropic.RateLimitError) return { kind: "failed", message: "Anthropic is rate-limiting this key. Wait a minute and try again." };
    if (error instanceof Anthropic.APIError) return { kind: "failed", message: `Anthropic returned an error (${error.status}): ${error.message}` };
    if (error instanceof Anthropic.APIConnectionError) return { kind: "failed", message: "Couldn't reach Anthropic. Check the connection." };
    throw error;
  }
}
