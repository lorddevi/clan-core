import { createSignal, createEffect, Show, onCleanup, untrack } from "solid-js";
import { useNavigate } from "@solidjs/router";
import {
  ChatInterface,
  Message,
  SessionState,
  ProposedInstance,
} from "@/src/components/ChatInterface/ChatInterface";
import { activeClanURI } from "@/src/stores/clan";
import { buildServicePath } from "@/src/hooks/clan";
import * as api from "@/src/api";
import { aiChatOpen } from "@/src/routes/Layout";
import { css } from "@linaria/core";

export interface ChatWindowProps {
  placeholder?: string;
}

const CHAT_STORAGE_KEY = "clan-chat-history";
const FADE_OUT_DURATION = 500; // ms - matches CSS animation duration (used as fallback)

// Load persisted chat state from localStorage
function loadChatState(clanUri: string | undefined) {
  if (!clanUri) return { messages: [], sessionState: {} };

  try {
    const stored = localStorage.getItem(`${CHAT_STORAGE_KEY}-${clanUri}`);
    if (!stored) return { messages: [], sessionState: {} };

    const parsed = JSON.parse(stored);
    return {
      messages: parsed.messages || [],
      sessionState: parsed.sessionState || {},
    };
  } catch (err) {
    console.error("Failed to load chat state:", err);
    return { messages: [], sessionState: {} };
  }
}

// Save chat state to localStorage
function saveChatState(
  clanUri: string | undefined,
  messages: Message[],
  sessionState: SessionState,
) {
  if (!clanUri) return;

  try {
    localStorage.setItem(
      `${CHAT_STORAGE_KEY}-${clanUri}`,
      JSON.stringify({ messages, sessionState }),
    );
  } catch (err) {
    console.error("Failed to save chat state:", err);
  }
}

export const ChatWindow = (props: ChatWindowProps) => {
  const navigate = useNavigate();
  const [isOpen, setIsOpen] = aiChatOpen;

  // Load persisted state on mount (using current clan URI)
  const initialState = loadChatState(activeClanURI());
  const [messages, setMessages] = createSignal<Message[]>(
    initialState.messages,
  );
  const [isLoading, setIsLoading] = createSignal(false);
  const [loadingMessage, setLoadingMessage] =
    createSignal<string>("Processing");
  const [error, setError] = createSignal<string | null>(null);
  const [sessionState, setSessionState] = createSignal<SessionState>(
    initialState.sessionState,
  );
  const [proposedInstances, setProposedInstances] = createSignal<
    ProposedInstance[]
  >([]);
  const [isFadingOut, setIsFadingOut] = createSignal(false);

  // Persist state whenever messages, sessionState, or activeClanURI changes
  // Note: activeClanURI() is called inside the effect to maintain reactivity
  createEffect(() => {
    const currentClanUri = activeClanURI();
    saveChatState(currentClanUri, messages(), sessionState());
  });

  const handleClearChat = () => {
    const currentClanUri = activeClanURI();

    // Clear local state
    setMessages([]);
    setSessionState({});
    setProposedInstances([]);
    setError(null);

    // Clear localStorage
    if (currentClanUri) {
      try {
        localStorage.removeItem(`${CHAT_STORAGE_KEY}-${currentClanUri}`);
      } catch (err) {
        console.error("Failed to clear chat storage:", err);
      }
    }
  };

  // Helper function to handle navigation to proposed instance
  // Returns cleanup function for timeouts
  const navigateToProposedInstance = (
    instance: ProposedInstance,
    clanUri: string,
  ): (() => void) => {
    console.log("[ChatWindow] Starting fade out and navigation sequence");
    setIsFadingOut(true);

    const timeouts: NodeJS.Timeout[] = [];

    // Wait for fade out animation to complete (matches CSS animation duration)
    timeouts.push(
      setTimeout(() => {
        try {
          console.log("[ChatWindow] Fade out complete, preparing to navigate");

          // Clear state (don't set isOpen=false to avoid triggering slide-out animation)
          setIsFadingOut(false);
          setProposedInstances([]);

          const module = instance.module as {
            name: string;
            input?: string | null;
          };
          const servicePath = buildServicePath({
            clanURI: clanUri,
            id: module.name,
            module: {
              name: module.name,
              input: module.input,
            },
          });

          console.log(
            "[ChatWindow] Navigating to ServiceWorkflow with instance:",
            instance,
          );

          navigate(servicePath, {
            state: {
              proposedInstance: instance,
            },
          });
        } catch (err) {
          console.error("Failed to open service workflow:", err);
          setError(
            err instanceof Error
              ? err.message
              : "Failed to open service configuration",
          );
          setIsFadingOut(false);
        }
      }, FADE_OUT_DURATION),
    );

    return () => timeouts.forEach(clearTimeout);
  };

  // Effect: Automatically navigate when instances are proposed
  // Dependencies: proposedInstances(), activeClanURI()
  //
  // Race condition protection:
  // - Uses untracked isFadingOut check to prevent concurrent navigation attempts
  // - setIsFadingOut(true) is called synchronously in navigateToProposedInstance
  // - If proposedInstances updates during navigation, effect returns early
  // - onCleanup cancels pending timeouts if effect re-runs before navigation completes
  createEffect(() => {
    const instances = proposedInstances();
    const currentClanUri = activeClanURI();

    console.log("[ChatWindow] Navigation effect triggered:", {
      instances_length: instances.length,
      instances,
      currentClanUri,
      isFadingOut: untrack(isFadingOut),
    });

    // Guard: prevent concurrent navigation attempts
    // Note: Use untrack to check isFadingOut without creating reactive dependency
    if (instances.length === 0 || !currentClanUri || untrack(isFadingOut)) {
      return;
    }

    // Start navigation sequence for first proposed instance
    // The cleanup function cancels pending navigation if effect re-runs or component unmounts
    const cleanup = navigateToProposedInstance(instances[0], currentClanUri);
    onCleanup(cleanup);
  });

  const handleSendMessage = async (
    message: string,
    currentSessionState?: SessionState,
  ) => {
    const currentClanUri = activeClanURI();
    if (!currentClanUri) {
      setError("No active clan selected. Please open or create a clan first.");
      return;
    }

    setIsLoading(true);
    setLoadingMessage("Processing your request");
    setError(null);

    try {
      // Build conversation history from current state
      // ChatInterface handles optimistic UI updates locally, but we use our state for the API
      const apiConversationHistory = messages().map((msg) => ({
        role: msg.role as "system" | "user" | "assistant",
        content: msg.content,
        mode: msg.status || "normal",
      }));

      // Initial call with execute_next_action: false
      let response = await api.llm.sendChatMessage(currentClanUri, {
        user_message: message,
        conversation_history: apiConversationHistory,
        session_state: currentSessionState,
        execute_next_action: false,
      });

      // Auto-execute loop: Keep calling while next_action exists
      // This follows the pattern from clan-cli/clan_cli/ai/workflow.py:210-225
      while (response.next_action) {
        // Update loading message with current stage
        setLoadingMessage(response.next_action.description);
        console.log(
          `[ChatWindow] Auto-executing: ${response.next_action.description}`,
        );

        // Call again with execute_next_action: true and empty user_message
        response = await api.llm.sendChatMessage(currentClanUri, {
          user_message: "",
          conversation_history: response.conversation_history.map((msg) => ({
            role: msg.role as "system" | "user" | "assistant",
            content: msg.content,
            mode: msg.mode || "normal",
          })),
          session_state: response.session_state,
          execute_next_action: true,
        });
      }

      // Convert API response back to Message format
      const updatedMessages: Message[] = response.conversation_history.map(
        (msg) => ({
          role: msg.role as "user" | "assistant",
          content: msg.content,
          timestamp: Date.now(),
          status: msg.mode !== "normal" ? msg.mode : undefined,
        }),
      );

      console.log("[ChatWindow] Final response:", {
        proposed_instances: response.proposed_instances,
        requires_user_response: response.requires_user_response,
        assistant_message: response.assistant_message,
      });

      setMessages(updatedMessages);
      setSessionState(response.session_state);
      setProposedInstances(
        response.proposed_instances as unknown as ProposedInstance[],
      );

      if (response.error) {
        setError(response.error);
      }
    } catch (err) {
      console.error("Failed to send chat message:", err);
      setError(
        err instanceof Error
          ? err.message
          : "Failed to communicate with assistant",
      );
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <>
      {/* Sliding Chat Window */}
      <div
        class={styles.container}
        // We dont use classList
        // classList={{
        //   [styles.open]: isOpen(),
        //   [styles.closed]: !isOpen(),
        //   [styles.fadingOut]: isFadingOut(),
        // }}
      >
        <div class={styles.panel}>
          <ChatInterface
            messages={messages()}
            isLoading={isLoading()}
            loadingMessage={loadingMessage()}
            error={error()}
            sessionState={sessionState()}
            proposedInstances={proposedInstances()}
            onSendMessage={handleSendMessage}
            onClearChat={handleClearChat}
            welcomeMessage={"Clan Agent"}
            placeholder={props.placeholder}
            maxHeight="calc(100vh - 5rem)"
            autoFocus={isOpen()}
          />
        </div>
      </div>

      <div
        class={styles.backdrop}
        onClick={() => {
          console.log("[ChatWindow] Backdrop clicked, closing chat window");
          setIsOpen(false);
        }}
      />
    </>
  );
};

const styles = {
  backdrop: css`
    position: fixed;
    top: 0;
    left: 0;
    width: 100vw;
    height: 100vh;
    background: rgba(0, 0, 0, 0.3);
    z-index: 9;
  `,
  container: css`
    z-index: 10;
    position: fixed;
    left: 17rem;
    right: 1rem;
    top: 1rem;
    bottom: 1rem;
    display: flex;
    justify-content: center;
    align-items: center;
    pointer-events: none;
  `,
  panel: css`
    pointer-events: auto;
    width: 577px;
    margin: 0 auto;
    background:
      linear-gradient(
        135deg,
        rgba(255, 255, 255, 0.576),
        rgba(255, 255, 255, 0.288) 20%
      ),
      linear-gradient(
        135deg,
        rgba(255, 255, 255, 0.16),
        rgba(255, 255, 255, 0.08)
      );
    padding: 8px;
    border-radius: 8px;
    box-shadow:
      inset 1px 1px 1px #fff,
      inset -1px -1px 1px #ffffff60;
    z-index: 999;
  `,
};
