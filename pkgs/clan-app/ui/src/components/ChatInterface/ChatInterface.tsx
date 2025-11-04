import {
  createSignal,
  createEffect,
  For,
  Show,
  mergeProps,
  onCleanup,
} from "solid-js";
import cx from "classnames";
import { Typography } from "@/src/components/Typography/Typography";
import Icon from "@/src/components/Icon/Icon";
import { SessionState, ProposedInstance } from "@/src/api/llm";
import { css } from "@linaria/core";
import { aiChatOpen } from "@/src/routes/Layout";

// Re-export types for convenience
export type { SessionState, ProposedInstance } from "@/src/api/llm";

/**
 * UI message format for chat interface
 */
export interface Message {
  role: "user" | "assistant";
  content: string;
  timestamp?: number;
  status?: string; // Status from progress events (e.g., "analyzing", "fetching", "selecting", "reviewing")
}

export interface ChatInterfaceProps {
  messages?: Message[];
  onSendMessage?: (
    message: string,
    sessionState?: SessionState,
  ) => void | Promise<void>;
  onClearChat?: () => void;
  isLoading?: boolean;
  loadingMessage?: string;
  error?: string | null;
  sessionState?: SessionState;
  proposedInstances?: ProposedInstance[];
  placeholder?: string;
  welcomeMessage?: string;
  maxHeight?: string;
  autoFocus?: boolean;
}

export const ChatInterface = (props: ChatInterfaceProps) => {
  const merged = mergeProps(
    {
      messages: [],
      isLoading: false,
      loadingMessage: "Processing",
      error: null,
      sessionState: {},
      proposedInstances: [],
      placeholder: "Type your message...",
      maxHeight: "600px",
      autoFocus: false,
    },
    props,
  );

  const [inputValue, setInputValue] = createSignal("");
  const [localMessages, setLocalMessages] = createSignal<Message[]>(
    merged.messages,
  );

  let messagesEndRef: HTMLDivElement | undefined;
  let containerRef: HTMLDivElement | undefined;
  let textAreaRef: HTMLTextAreaElement | undefined;

  // Sync external messages with local state
  createEffect(() => {
    setLocalMessages(merged.messages);
  });

  // Auto-scroll to bottom when messages change
  createEffect(() => {
    if (messagesEndRef && containerRef) {
      const messages = localMessages();
      if (messages.length > 0) {
        messagesEndRef.scrollIntoView({ behavior: "smooth" });
      }
    }
  });

  // Auto-focus input when autoFocus is true
  createEffect(() => {
    if (merged.autoFocus && textAreaRef) {
      textAreaRef.focus();
    }
  });

  const handleSend = async (e?: Event) => {
    e?.preventDefault();

    const message = inputValue().trim();
    if (!message || merged.isLoading) return;

    // Optimistically add user message
    const userMessage: Message = {
      role: "user",
      content: message,
      timestamp: Date.now(),
    };

    // Optimistically update local UI state
    setLocalMessages([...localMessages(), userMessage]);
    setInputValue("");

    // Call the callback if provided (parent manages its own state)
    if (merged.onSendMessage) {
      await merged.onSendMessage(message, merged.sessionState);
    }
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    // Send on Enter (without Shift)
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
      // Reset textarea height
      adjustTextareaHeight();
    }
    // Shift + Enter for newline
    // Matches most llm chat interfaces
  };

  const adjustTextareaHeight = () => {
    if (!textAreaRef) return;

    // Reset height to auto to get the correct scrollHeight
    textAreaRef.style.height = "auto";

    // Calculate new height (min 26px, max ~130px for 3 rows)
    const newHeight = Math.min(Math.max(textAreaRef.scrollHeight, 26), 75);
    textAreaRef.style.height = `${newHeight}px`;
  };

  const handleInput = (ev: InputEvent) => {
    setInputValue((ev.target as HTMLTextAreaElement).value);
    adjustTextareaHeight();
  };

  const [_, setAiChatOpen] = aiChatOpen;
  return (
    <div class={styles.panelInner}>
      {/* Header */}
      <div class={styles.titleBar}>
        <div class={styles.title}>Clan Agent</div>

        <div class={styles.controls}>
          <Show when={merged.onClearChat && localMessages().length > 0}>
            <button
              class={styles.control}
              onClick={merged.onClearChat}
              aria-label="Clear chat"
            >
              <Icon icon="Trash" size={12} />
            </button>
          </Show>
          <button class={styles.control}>
            <Icon icon="Minimize" size={12} />
          </button>
          <button class={styles.control} onClick={() => setAiChatOpen(false)}>
            <Icon icon="Close" size={12} />
          </button>
        </div>
      </div>

      {/* Messages Container */}
      <div
        ref={containerRef}
        class={styles.messages}
        style={{ "max-height": merged.maxHeight }}
      >
        <Show
          when={localMessages().length > 0}
          fallback={
            <>
              Hey W,
              <br /> is there anything I can help you with?
            </>
          }
        >
          <For each={localMessages()}>
            {(message) => (
              <div
                class={
                  message.role == "assistant"
                    ? styles.assistantMessage
                    : styles.userMessage
                }
              >
                {message.content}
              </div>
            )}
          </For>
        </Show>

        {/* Loading indicator */}
        <Show when={merged.isLoading}>
          <div class={cx(styles.assistantMessage)}>
            <div class={styles.messageContent}>
              <div class={styles.loadingIndicator}>
                <Typography hierarchy="body" size="s" family="mono">
                  {merged.loadingMessage}
                </Typography>
                <span class={styles.loadingDots}>
                  <span>.</span>
                  <span>.</span>
                  <span>.</span>
                </span>
              </div>
            </div>
          </div>
        </Show>

        {/* Error display */}
        <Show when={merged.error}>
          <div class={styles.errorContainer}>
            <div class={styles.errorBox}>
              <Icon icon="Attention" size="1rem" />
              <div class={styles.errorContent}>
                <Typography
                  hierarchy="label"
                  size="xs"
                  family="mono"
                  weight="bold"
                >
                  ERROR
                </Typography>
                <Typography hierarchy="body" size="s" family="mono">
                  {merged.error}
                </Typography>
              </div>
            </div>
          </div>
        </Show>

        {/* Proposed instances display */}
        <Show
          when={merged.proposedInstances && merged.proposedInstances.length > 0}
        >
          <div class={styles.proposedInstances}>
            <Typography
              hierarchy="label"
              size="xs"
              family="mono"
              weight="bold"
              color="secondary"
            >
              Proposed Services:
            </Typography>
            <For each={merged.proposedInstances}>
              {(instance) => (
                <div class={styles.instanceChip}>
                  <Typography hierarchy="label" size="xs" family="mono">
                    {instance.module.name}
                  </Typography>
                </div>
              )}
            </For>
          </div>
        </Show>

        {/* Scroll anchor */}
        <div ref={messagesEndRef} />
      </div>

      {/* Input Area */}
      <form class={styles.inputBar} on:submit={handleSend}>
        {/* <div class={styles.textareaContainer}> */}
        <textarea
          ref={(el) => {
            textAreaRef = el;
          }}
          class={styles.inputBarInput}
          value={inputValue()}
          onInput={handleInput}
          placeholder={merged.placeholder}
          onKeyDown={handleKeyDown}
          rows={1}
        />
        <button
          type="submit"
          class={styles.inputBarSubmit}
          disabled={!inputValue().trim() || merged.isLoading}
        >
          <Icon icon="ArrowTop" size="10" inverted />
        </button>
      </form>
    </div>
  );
};

const styles = {
  panelInner: css`
    background: #fff;
    height: 400px;
    border-radius: 8px;
    border: 1px solid #fff;
    overflow: hidden;
    position: relative;
    display: flex;
    flex-direction: column;
  `,
  titleBar: css`
    background: rgba(255, 255, 255, 0.85);
    z-index: 10;
    backdrop-filter: blur(1.5px);
    position: absolute;
    left: 0;
    right: 0;
    top: 0;
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding-left: 12px;
    padding-right: 6px;
    padding-top: 5px;
    padding-bottom: 5px;
    overflow: hidden;
    border-bottom: 1px solid #e7f2f4;
    border-image: linear-gradient(
        to right,
        #ffffff00,
        #e7f2f4 15%,
        #e7f2f4 85%,
        #ffffff00
      )
      0 0 1 0;
  `,
  title: css`
    font-family: "Geist Mono", monospace;
    font-size: 12px;
    font-weight: 500;
  `,
  controls: css`
    display: flex;
    gap: 8px;
    background: #fff;
    border-radius: 999em;
    padding: 4px 6px;
    box-shadow: 0 7px 29px rgba(100, 100, 111, 0.3);
  `,
  control: css`
    padding: 4px 3px;
  `,
  messages: css`
    padding: 45px 10px 0 10px;
    overflow: auto;
    flex: 1;
    font-size: 1rem;
    font-family: "Geist", serif;
    display: flex;
    gap: 10px;
    flex-direction: column;
  `,
  assistantMessage: css`
    white-space: pre-wrap;
    word-wrap: break-word;

    padding: 12px 16px;
    max-width: 90%;
  `,
  userMessage: css`
    white-space: pre-wrap;
    word-wrap: break-word;

    padding-left: 16px;
    align-self: flex-end;
    max-width: 80%;
    background: #e7f2f4;
    margin-right: 6px;
    border-radius: 10px;
    padding: 8px 16px;
  `,

  inputBar: css`
    border-radius: 20px;
    border: 1px solid rgba(175, 198, 202, 0.33);
    box-shadow: 0 2px 8px 0 rgba(99, 99, 99, 0.08);
    margin: 10px 10px 18px;
    display: flex;
    padding-top: 6px;
    padding-bottom: 6px;
    padding-left: 18px;
    padding-right: 7px;
    overflow: hidden;
    align-items: center;
    gap: 10px;
  `,

  inputBarInput: css`
    flex: 1;
    outline: 0;
    font-size: 1rem;
    font-family: "Geist", serif;
    min-height: 26px;
    max-height: 75px;
    overflow-y: auto;
    resize: none;
    background: transparent;
  `,

  inputBarSubmit: css`
    display: flex;
    justify-content: center;
    align-items: center;
    border-radius: 30px;
    width: 18px;
    height: 18px;
    color: #fff;
    background: linear-gradient(
      180deg,
      var(--clr-bg-inv-1, #4b6767) 0%,
      var(--clr-bg-inv-4, #203637) 100%
    );

    &:disabled {
      background: #a1b3b5;
    }
  `,
};
