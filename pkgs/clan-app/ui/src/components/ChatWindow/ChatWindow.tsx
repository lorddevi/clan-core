import { createSignal, createEffect, onCleanup, on } from "solid-js";
import { useNavigate } from "@solidjs/router";
import {
  ChatInterface,
  Message,
  SessionState,
  ProposedInstance,
} from "@/src/components/ChatInterface/ChatInterface";
import { activeClanURI } from "@/src/stores/clan";
import { buildServicePath, useClanURI } from "@/src/hooks/clan";
import * as api from "@/src/api";
import { aiChatOpen } from "@/src/routes/Layout";
import { css } from "@linaria/core";
import { makePersisted } from "@solid-primitives/storage";
import { createStore } from "solid-js/store";

const CHAT_STORAGE_KEY = "clan-chat-history";
const FADE_OUT_DURATION = 500; // ms - matches CSS animation duration (used as fallback)

// key = `${CHAT_STORAGE_KEY}-${clanUri}`

export interface ChatState {
  messages: Message[];
  session: SessionState;
}

export const ChatWindow = () => {
  const [isOpen, setIsOpen] = aiChatOpen;
  const clanUri = useClanURI();
  const navigate = useNavigate();

  const [store, setStore] = makePersisted(
    createStore<ChatState>({
      messages: [],
      session: {},
    }),
    {
      name: `${CHAT_STORAGE_KEY}-${clanUri}`,
      storage: localStorage,
    },
  );
  const [isLoading, setIsLoading] = createSignal(false);
  const [loadingMessage, setLoadingMessage] =
    createSignal<string>("Processing");
  const [error, setError] = createSignal<string | null>(null);
  const [proposedInstances, setProposedInstances] = createSignal<
    ProposedInstance[]
  >([]);

  // const [isFadingOut, setIsFadingOut] = createSignal(false);

  const handleClearChat = () => {
    const currentClanUri = activeClanURI();

    // Clear chat state
    setStore({
      messages: [],
      session: {},
    });
    setProposedInstances([]);
    setError(null);
  };

  // Helper function to handle navigation to proposed instance
  // Returns cleanup function for timeouts
  const navigateToProposedInstance = (
    instance: ProposedInstance,
    clanUri: string,
  ): (() => void) => {
    console.log("[ChatWindow] Starting fade out and navigation sequence");

    const timeouts: NodeJS.Timeout[] = [];

    // Wait for fade out animation to complete (matches CSS animation duration)
    timeouts.push(
      setTimeout(() => {
        try {
          console.log("[ChatWindow] Fade out complete, preparing to navigate");

          // setProposedInstances([]);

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
          // setIsFadingOut(false);
        }
      }, FADE_OUT_DURATION),
    );

    return () => timeouts.forEach(clearTimeout);
  };

  // Navigate when proposedInstances changes
  // This opens up the service workflow for the first proposed instance
  createEffect(
    on(proposedInstances, (instances) => {
      if (instances.length === 0) {
        return;
      }

      console.log("[ChatWindow] Navigation effect triggered:", {
        instances_length: instances.length,
        instances,
      });

      const cleanup = navigateToProposedInstance(instances[0], clanUri);
      onCleanup(cleanup);
    }),
  );

  const handleSendMessage = async (message: Message) => {
    const currentSessionState = store.session;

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
      const apiConversationHistory = store.messages
        .filter((msg) => !msg.mock)
        .map((msg) => ({
          role: msg.role,
          content: msg.content,
          mode: msg.status || "normal",
        }));
      // Optimistically add user message to conversation history
      setStore("messages", [...apiConversationHistory, message]);

      // Initial call with execute_next_action: false
      let response = await api.llm.sendChatMessage(currentClanUri, {
        user_message: message.content,
        conversation_history: apiConversationHistory,
        session_state: currentSessionState,
        execute_next_action: false,
      });

      // Auto-execute loop: Keep calling while next_action exists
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
            role: msg.role,
            content: msg.content,
            mode: msg.mode || "normal",
          })),
          session_state: response.session_state,
          execute_next_action: true,
        });
      }

      // Convert API response back to Message format
      console.log("[ChatWindow] Received response from assistant:", response);
      const updatedMessages: Message[] = response.conversation_history.map(
        (msg) => ({
          role: msg.role,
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

      setStore("messages", updatedMessages);
      setStore("session", response.session_state);

      setProposedInstances(response.proposed_instances);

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
      <div class={styles.container}>
        <div class={styles.panel}>
          <ChatInterface
            messages={store.messages}
            isLoading={isLoading()}
            loadingMessage={loadingMessage()}
            error={error()}
            proposedInstances={proposedInstances()}
            onSendMessage={handleSendMessage}
            onClearChat={handleClearChat}
            welcomeMessage={"Clan Agent"}
            placeholder={""}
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
    z-index: 20;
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
