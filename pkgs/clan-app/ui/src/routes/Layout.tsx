import { Component, createEffect, createSignal, on, Show } from "solid-js";
import { RouteSectionProps, useNavigate } from "@solidjs/router";
import { activeClanURI } from "@/src/stores/clan";
import { navigateToClan } from "@/src/hooks/clan";
import { ChatWindow } from "@/src/components/ChatWindow/ChatWindow";

export const Layout: Component<RouteSectionProps> = (props) => {
  const navigate = useNavigate();
  const [isChatOpen, setIsChatOpen] = createSignal(false);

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

  return (
    <div class="size-full h-screen">
      {props.children}
      {/* Only render ChatWindow when NOT on a service page */}
      <Show when={!props.location.pathname.includes("/services/")}>
        <ChatWindow
          isOpen={isChatOpen()}
          onToggle={setIsChatOpen}
          welcomeMessage="Clan Assistant"
          placeholder=""
        />
      </Show>
    </div>
  );
};
