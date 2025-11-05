import {
  createSignal,
  createEffect,
  For,
  Show,
  mergeProps,
  createResource,
} from "solid-js";
import cx from "classnames";
import Icon from "@/src/components/Icon/Icon";
import { SessionState, ProposedInstance } from "@/src/api/llm";
import { css } from "@linaria/core";
import { aiChatOpen } from "@/src/routes/Layout";
import { renderMarkdownToHtml } from "../Markdown/render";
import { Alert } from "../Alert/Alert";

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
        <div class={styles.assistantMessage}>
          Hey W 👋,
          <br />
          is there anything I can help you with?
        </div>
        <Show when={localMessages().length > 0} fallback={null}>
          <For each={localMessages()}>
            {(message) => {
              const [html] = createResource(
                () => message.content,
                renderMarkdownToHtml,
              );
              return (
                <div
                  class={
                    message.role === "assistant"
                      ? styles.assistantMessage
                      : styles.userMessage
                  }
                >
                  <Show
                    when={html() && message.role === "assistant"}
                    fallback={message.content}
                  >
                    <div innerHTML={html()} class={styles.markdownContent} />
                  </Show>
                </div>
              );
            }}
          </For>
        </Show>

        {/* Loading indicator */}
        <Show when={merged.isLoading}>
          <div class={cx(styles.assistantMessage)}>
            <div class={styles.loadingIndicator}>
              {merged.loadingMessage}
              <span class={styles.loadingDots}>
                <span>.</span>
                <span>.</span>
                <span>.</span>
              </span>
            </div>
          </div>
        </Show>

        {/* Error display */}
        <Show when={merged.error}>
          <div class={styles.assistantMessage}>
            <Alert
              icon="Attention"
              type="error"
              title="Error"
              description={merged.error || "An unknown error occurred."}
            />
          </div>
        </Show>

        {/* Proposed instances display */}
        <Show
          when={merged.proposedInstances && merged.proposedInstances.length > 0}
        >
          <div class={styles.proposedInstances}>
            <span>Proposed Services</span>
            <For each={merged.proposedInstances}>
              {(instance) => (
                <span class={styles.instanceChip}>
                  <Icon icon="Code" />
                  {instance.module.name}
                </span>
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
        <button type="button">
          <Icon icon="Voice" size="16" />
        </button>
        <button
          type="submit"
          class={styles.inputBarSubmit}
          disabled={!inputValue().trim() || merged.isLoading}
        >
          <Icon icon="ArrowTop" size="12" inverted />
        </button>
      </form>
    </div>
  );
};

const styles = {
  instanceChip: css`
    display: flex;
    flex-direction: row;
    width: fit-content;
    padding: 4px 12px;
    gap: 4px;
    align-items: center;
    border-radius: 4px;
    transition: all 0.2s ease;
  `,
  proposedInstances: css`
    display: flex;
    gap: 8px;
    flex-direction: column;
    margin-top: 12px;
    margin-bottom: 12px;
    padding: 12px;
    box-shadow: 0 7px 29px rgba(100, 100, 111, 0.1);
    border-radius: 1px;
  `,
  loadingIndicator: css`
    display: flex;
    align-items: center;
    gap: 4px;
    font-family: "Geist Mono", serif;
    font-size: 14px;
  `,

  loadingDots: css`
    span {
      animation: loadingDot 1.4s infinite;
    }
    span:nth-child(1) {
      animation-delay: 0s;
    }
    span:nth-child(2) {
      animation-delay: 0.2s;
    }
    span:nth-child(3) {
      animation-delay: 0.4s;
    }

    @keyframes loadingDot {
      0%,
      60%,
      100% {
        opacity: 0.3;
      }
      30% {
        opacity: 1;
      }
    }
  `,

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

  markdownContent: css`
    /* Remove all default margins first */
    & > * {
      margin: 0;
    }

    /* Add spacing only between adjacent elements */
    & > * + * {
      margin-top: 0.5em;
    }

    /* Paragraphs */
    & p {
      margin: 0;
    }

    /* Lists */
    & ul,
    & ol {
      margin: 0;
      padding-left: 1.5em;
      list-style: disc;
    }

    & li {
      margin: 0;
    }

    /* Horizontal rule */
    & hr {
      outline: none;
      border: none;
      border-top: 1px solid rgba(231, 242, 244, 1);
      margin: 0 0;
    }

    /* Headings */
    & h1,
    & h2,
    & h3,
    & h4,
    & h5,
    & h6 {
      margin: 0;
      font-weight: 600;
    }

    /* Add more space before headings (except first) */
    & > * + h1,
    & > * + h2,
    & > * + h3,
    & > * + h4,
    & > * + h5,
    & > * + h6 {
      margin-top: 1em;
    }

    & h1 {
      font-size: 1.5em;
    }
    & h2 {
      font-size: 1.3em;
    }
    & h3 {
      font-size: 1.1em;
    }

    /* Code blocks */
    & pre {
      background: rgba(0, 0, 0, 0.05);
      padding: 0.75em;
      border-radius: 4px;
      overflow-x: auto;
      margin: 0;
    }

    & code {
      font-family: "Geist Mono", monospace;
      font-size: 0.9em;
    }

    & :not(pre) > code {
      background: rgba(0, 0, 0, 0.05);
      padding: 0.2em 0.4em;
      border-radius: 3px;
    }

    /* Blockquotes */
    & blockquote {
      border-left: 3px solid rgba(0, 0, 0, 0.2);
      padding-left: 1em;
      margin: 0;
      color: rgba(0, 0, 0, 0.7);
    }

    /* Links */
    & a {
      color: #0066cc;
      text-decoration: none;
      &:hover {
        text-decoration: underline;
      }
    }

    /* Tables */
    & table {
      border-collapse: collapse;
      width: 100%;
      margin: 0;
    }

    & th,
    & td {
      border: 1px solid rgba(0, 0, 0, 0.1);
      padding: 0.5em;
      text-align: left;
    }

    & th {
      background: rgba(0, 0, 0, 0.05);
      font-weight: 600;
    }
  `,
};
