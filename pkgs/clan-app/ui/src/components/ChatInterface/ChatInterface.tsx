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
import { Button } from "@/src/components/Button/Button";
import { TextArea } from "@/src/components/Form/TextArea";
import Icon from "@/src/components/Icon/Icon";
import { SessionState, ProposedInstance } from "@/src/api/llm";
import styles from "./ChatInterface.module.css";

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
      welcomeMessage: "Chat Interface Ready",
      maxHeight: "600px",
      autoFocus: false,
    },
    props,
  );

  const [inputValue, setInputValue] = createSignal("");
  const [localMessages, setLocalMessages] = createSignal<Message[]>(
    merged.messages,
  );
  const [isFocused, setIsFocused] = createSignal(false);
  const [cursorOffset, setCursorOffset] = createSignal({ left: 0, top: 0 });

  let messagesEndRef: HTMLDivElement | undefined;
  let containerRef: HTMLDivElement | undefined;
  let textareaRef: HTMLTextAreaElement | undefined;
  let mirrorElement: HTMLDivElement | null = null;
  let animationFrameId: number | null = null;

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
    if (merged.autoFocus && textareaRef) {
      textareaRef.focus();
    }
  });

  // Create cached mirror element for cursor position calculation
  const getMirrorElement = () => {
    if (!mirrorElement) {
      mirrorElement = document.createElement("div");
      mirrorElement.style.position = "absolute";
      mirrorElement.style.visibility = "hidden";
      mirrorElement.style.whiteSpace = "pre-wrap";
      mirrorElement.style.wordWrap = "break-word";
      mirrorElement.style.pointerEvents = "none";
      document.body.appendChild(mirrorElement);
    }
    return mirrorElement;
  };

  // Calculate cursor position for block cursor (batched with RAF)
  const updateCursorPosition = () => {
    if (!textareaRef || !isFocused()) return;

    // Cancel pending animation frame
    if (animationFrameId !== null) {
      cancelAnimationFrame(animationFrameId);
    }

    // Batch cursor updates with requestAnimationFrame
    animationFrameId = requestAnimationFrame(() => {
      if (!textareaRef || !isFocused()) return;

      const pos = textareaRef.selectionStart;
      if (pos === undefined || pos === null) return;

      try {
        const mirror = getMirrorElement();
        const style = window.getComputedStyle(textareaRef);

        // Update mirror styles to match textarea exactly
        mirror.style.font = style.font;
        mirror.style.fontSize = style.fontSize;
        mirror.style.fontFamily = style.fontFamily;
        mirror.style.fontWeight = style.fontWeight;
        mirror.style.lineHeight = style.lineHeight;
        mirror.style.padding = style.padding;
        mirror.style.border = style.border;
        mirror.style.boxSizing = style.boxSizing;
        mirror.style.wordWrap = style.wordWrap;
        mirror.style.overflowWrap = style.overflowWrap;
        mirror.style.wordBreak = style.wordBreak;
        mirror.style.display = "block";
        mirror.style.width = `${textareaRef.offsetWidth}px`;

        const value = textareaRef.value;
        const textBeforeCursor = value.substring(0, pos);

        // Clear previous content and add new text
        mirror.textContent = textBeforeCursor;

        // Add a zero-width marker span at cursor position
        // Using zero-width prevents it from wrapping to next line
        const marker = document.createElement("span");
        marker.style.display = "inline-block";
        marker.style.width = "0";
        marker.style.height = "1em";
        mirror.appendChild(marker);

        // Get marker position
        const markerRect = marker.getBoundingClientRect();
        const mirrorRect = mirror.getBoundingClientRect();

        const left = markerRect.left - mirrorRect.left;
        const top = markerRect.top - mirrorRect.top;

        // Add wrapper's padding-top offset (3px = 0.1875rem)
        // This accounts for .textareaWrapper's padding-top
        const WRAPPER_PADDING_TOP = 3;

        setCursorOffset({ left, top: top + WRAPPER_PADDING_TOP });
      } catch (error) {
        console.error("Failed to calculate cursor position:", error);
      }
    });
  };

  // Cleanup on unmount
  onCleanup(() => {
    if (animationFrameId !== null) {
      cancelAnimationFrame(animationFrameId);
    }
    if (mirrorElement && mirrorElement.parentNode) {
      mirrorElement.parentNode.removeChild(mirrorElement);
      mirrorElement = null;
    }
  });

  const handleSend = async () => {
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
    }
  };

  const handleFocus = () => {
    setIsFocused(true);
    updateCursorPosition();
  };

  const handleBlur = () => {
    setIsFocused(false);
  };

  const formatTimestamp = (timestamp?: number) => {
    if (!timestamp) return "";
    const date = new Date(timestamp);
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  };

  return (
    <div class={styles.chatInterface}>
      {/* Header */}
      <div class={styles.header}>
        <div class={styles.headerContent}>
          <Icon icon="AI" size="1.25rem" />
          <Typography hierarchy="label" family="mono" weight="bold">
            {merged.welcomeMessage}
          </Typography>
        </div>
        <div class={styles.headerActions}>
          <Show when={merged.onClearChat && localMessages().length > 0}>
            <Button
              hierarchy="secondary"
              size="xs"
              icon="Trash"
              ghost
              onClick={merged.onClearChat}
              aria-label="Clear chat"
              in="ChatInterface"
            />
          </Show>
          <div class={styles.statusIndicator}>
            <span
              class={cx(styles.statusDot, {
                [styles.active]: !merged.isLoading,
                [styles.loading]: merged.isLoading,
              })}
            />
          </div>
        </div>
      </div>

      {/* Messages Container */}
      <div
        ref={containerRef}
        class={styles.messagesContainer}
        style={{ "max-height": merged.maxHeight }}
      >
        <Show
          when={localMessages().length > 0}
          fallback={
            <div class={styles.emptyState}>
              <Typography hierarchy="body" family="mono" color="tertiary">
                {"> What should your machines do?"}
              </Typography>
            </div>
          }
        >
          <For each={localMessages()}>
            {(message) => (
              <div
                class={cx(styles.message, {
                  [styles.userMessage]: message.role === "user",
                  [styles.assistantMessage]: message.role === "assistant",
                })}
              >
                <div class={styles.messageHeader}>
                  <Typography
                    hierarchy="label"
                    size="xs"
                    family="mono"
                    weight="bold"
                    color={message.role === "user" ? "primary" : "secondary"}
                  >
                    {message.role === "user"
                      ? "> USER"
                      : message.status
                        ? `$ ASSISTANT (${message.status})`
                        : "$ ASSISTANT"}
                  </Typography>
                  <Show when={message.timestamp}>
                    <Typography
                      hierarchy="label"
                      size="xs"
                      family="mono"
                      color="quaternary"
                    >
                      {formatTimestamp(message.timestamp)}
                    </Typography>
                  </Show>
                </div>
                <div class={styles.messageContent}>
                  <Typography hierarchy="body" size="s" family="mono">
                    {message.content}
                  </Typography>
                </div>
              </div>
            )}
          </For>
        </Show>

        {/* Loading indicator */}
        <Show when={merged.isLoading}>
          <div class={cx(styles.message, styles.assistantMessage)}>
            <div class={styles.messageHeader}>
              <Typography
                hierarchy="label"
                size="xs"
                family="mono"
                weight="bold"
                color="secondary"
              >
                $ ASSISTANT
              </Typography>
            </div>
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
      <div class={styles.inputArea}>
        <div class={styles.inputWrapper}>
          <div class={styles.inputPrompt}>
            <Typography hierarchy="label" size="s" family="mono" weight="bold">
              {">"}
            </Typography>
          </div>
          <div class={styles.textareaWrapper}>
            <TextArea
              ref={(el: HTMLElement) => {
                // TextArea wraps the textarea in a TextField div, so we query for it
                textareaRef = el.querySelector("textarea") || undefined;
              }}
              value={inputValue()}
              onChange={(value) => {
                if (typeof value === "string") {
                  setInputValue(value);
                }
              }}
              input={{
                placeholder: merged.placeholder,
                onKeyDown: handleKeyDown,
                onKeyUp: updateCursorPosition,
                onClick: updateCursorPosition,
                onInput: updateCursorPosition,
                onFocus: handleFocus,
                onBlur: handleBlur,
              }}
              autoResize
              minRows={1}
              maxRows={5}
              ghost
              size="s"
            />
            {/* Block cursor */}
            <Show when={isFocused()}>
              <div
                class={styles.blockCursor}
                style={{
                  left: `${cursorOffset().left}px`,
                  top: `${cursorOffset().top}px`,
                }}
              />
            </Show>
          </div>
          <div class={styles.sendButtonWrapper}>
            <span class={styles.keyHint}>Enter ↵</span>
            <Button
              hierarchy="primary"
              size="xs"
              icon="ArrowRight"
              onClick={handleSend}
              disabled={!inputValue().trim() || merged.isLoading}
              in="ChatInterface"
            />
          </div>
        </div>
      </div>
    </div>
  );
};
