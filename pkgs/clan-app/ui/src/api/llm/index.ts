import client from "@api/clan/client";

/**
 * Chat message structure for LLM conversation
 */
export interface ChatMessage {
  role: "system" | "user" | "assistant";
  content: string;
  mode: string;
}

/**
 * Session state tracking the LLM workflow progress
 */
export interface SessionState {
  pending_final_decision?: {
    service_name?: string;
    service_summary?: string;
    [key: string]: unknown;
  };
  pending_service_selection?: {
    readme_results?: Record<
      string,
      string | number | boolean | null | unknown[] | Record<string, unknown>
    >[];
    [key: string]: unknown;
  };
  [key: string]: unknown;
}

/**
 * Proposed service instance from the LLM
 */
export interface ProposedInstance {
  module: {
    name: string;
    input?: string | null;
  };
  roles?: Record<
    string,
    {
      machines?: Record<string, unknown>;
      tags?: Record<string, unknown>;
    }
  >;
}

/**
 * Next action descriptor for pending operations
 */
export interface NextAction {
  type: "discovery" | "fetch_readmes" | "service_selection" | "final_decision";
  description: string;
  estimated_duration_seconds: number;
  details: Record<string, unknown>;
}

/**
 * Request payload for a chat turn with the LLM
 */
export interface ChatTurnRequest {
  user_message: string;
  conversation_history?: ChatMessage[];
  provider?: "openai" | "ollama" | "claude";
  session_state?: SessionState;
  execute_next_action?: boolean;
}

/**
 * Response from the LLM after processing a chat turn
 */
export interface ChatTurnResponse {
  next_action: NextAction | null;
  proposed_instances: ProposedInstance[];
  conversation_history: ChatMessage[];
  assistant_message: string;
  requires_user_response: boolean;
  error: string | null;
  session_state: SessionState;
}

/**
 * Send a message to the LLM and get a response
 *
 * @param flakeIdentifier - The clan directory path
 * @param request - The chat turn request
 * @param signal - Optional abort signal for cancellation
 * @returns The LLM response with conversation history and proposed instances
 */
export async function sendChatMessage(
  flakeIdentifier: string,
  request: ChatTurnRequest,
  signal?: AbortSignal,
): Promise<ChatTurnResponse> {
  // TODO: Backend needs to handle string paths properly. For now, tracing is disabled.
  // When enabled, use: const traceFile = "clan-llm-trace.json";
  const traceFile = null;

  const response = await client.post("get_llm_turn", {
    signal,
    body: {
      user_request: request.user_message,
      flake: {
        identifier: flakeIdentifier,
      },
      conversation_history: request.conversation_history || null,
      provider: request.provider || "claude",
      trace_file: traceFile,
      session_state: request.session_state || null,
      execute_next_action: request.execute_next_action || false,
    },
  });

  if (response.status === "error") {
    console.error("[LLM] Error:", response.errors);
    throw new Error(response.errors[0]?.message || "LLM request failed");
  }

  return response.data as unknown as ChatTurnResponse;
}
