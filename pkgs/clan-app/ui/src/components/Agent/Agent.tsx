import { css } from "@linaria/core";
import Icon from "../Icon/Icon";
import { createSignal, For } from "solid-js";
import * as api from "@/src/api";

interface Message {
  role: "user" | "assistant";
  content: string;
  timestamp?: number;
  status?: string; // Status from progress events (e.g., "analyzing", "fetching", "selecting", "reviewing")
}

export default function Agent() {
  const [inputValue, setInputValue] = createSignal("");
  const [messages, setMessages] = createSignal<Message[]>([
    {
      role: "assistant",
      content: "Hey mate, what are you working on?",
    },
  ]);

  const onSubmit = (ev: Event) => {
    ev.preventDefault();
    const userMessage: Message = {
      role: "user",
      content: inputValue(),
      timestamp: Date.now(),
    };
    setMessages([...messages(), userMessage]);
    setInputValue("");
  };
  return (
    <div class={styles.container}>
      <div class={styles.panel}>
        <div class={styles.panelInner}>
          <div class={styles.titleBar}>
            <div class={styles.title}>Clan Agent</div>
            <div class={styles.controls}>
              <div class={styles.control}>
                <Icon icon="Minimize" size={9} />
              </div>
              <div class={styles.control}>
                <Icon icon="Close" size={9} />
              </div>
            </div>
          </div>
          <div class={styles.messages}>
            <For each={messages()}>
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
          </div>
          <form class={styles.inputBar} on:submit={onSubmit}>
            <input
              type="text"
              class={styles.inputBarInput}
              value={inputValue()}
              onInput={(ev) => setInputValue(ev.target.value)}
            />
            <button class={styles.inputBarSubmit}>
              <Icon icon="ArrowTop" size="10" inverted />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}

// TODO: extract font family linaria css to an individual file
const styles = {
  container: css`
    position: fixed;
    left: 17rem;
    right: 1rem;
    top: 1rem;
    bottom: 1rem;
    display: flex;
    justify-content: center;
    align-items: center;
  `,
  panel: css`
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
    position: absolute;
    left: 0;
    right: 0;
    top: 0;
    display: flex;
    justify-content: space-between;
    align-items: center;
    height: 27px;
    padding-left: 12px;
    padding-right: 6px;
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
    font-size: 11px;
  `,
  controls: css`
    display: flex;
    background: #fff;
    border-radius: 999em;
    padding: 0 3px;
    box-shadow: 0 7px 29px rgba(100, 100, 111, 0.3);
  `,
  control: css`
    padding: 4px 3px;
  `,
  messages: css`
    padding: 40px 0 0 6px;
    overflow: auto;
    flex: 1;
    font-size: 14px;
    font-family: "Exposure", serif;
    display: flex;
    flex-direction: column;
  `,
  assistantMessage: css`
    padding: 8px;
    max-width: 90%;
  `,
  userMessage: css`
    padding-left: 16px;
    align-self: flex-end;
    max-width: 80%;
    background: #e7f2f4;
    margin-right: 6px;
    border-radius: 10px;
    padding: 8px;
  `,
  inputBar: css`
    border-radius: 999em;
    border: 1px solid rgba(175, 198, 202, 0.33);
    box-shadow: 0 2px 8px 0 rgba(99, 99, 99, 0.08);
    margin: 10px 10px 18px;
    display: flex;
    padding-left: 16px;
    padding-right: 7px;
    align-items: center;
    gap: 10px;
  `,
  inputBarInput: css`
    flex: 1;
    outline: 0;
    padding: 0;
    font-size: 14px;
    font-family: "Exposure", serif;
    height: 26px;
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
  `,
};
