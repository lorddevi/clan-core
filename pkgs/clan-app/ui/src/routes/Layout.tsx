import { Component, createEffect, createSignal, on, Show } from "solid-js";
import { RouteSectionProps, useNavigate } from "@solidjs/router";
import { activeClanURI } from "@/src/stores/clan";
import { navigateToClan } from "@/src/hooks/clan";
import { ChatWindow } from "@/src/components/ChatWindow/ChatWindow";

export const aiChatOpen = createSignal(false);

export const Layout: Component<RouteSectionProps> = (props) => {
  const navigate = useNavigate();
  const [isChatOpen, setIsChatOpen] = aiChatOpen;

  // check for an active clan uri and redirect if no clan is active
  createEffect(
    on(activeClanURI, (activeURI) => {
      console.debug("Active Clan URI changed:", activeURI);
      if (activeURI && !props.location.pathname.startsWith("/clans/")) {
        navigateToClan(navigate, activeURI);
      } else {
        navigate("/");
      }
    }),
  );

  createEffect(
    on(isChatOpen, (open) => {
      console.debug("AI Chat Open state changed:", open);
    }),
  );
  return (
    <div class="size-full h-screen">
      {props.children}
      <Show when={isChatOpen()}>
        <ChatWindow placeholder="" />
      </Show>
      {/* Only render ChatWindow when NOT on a service page */}
      {/* <Show when={!props.location.pathname.includes("/services/")}></Show> */}
    </div>
  );
};
