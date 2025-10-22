import type { Meta, StoryObj } from "storybook-solidjs-vite";
import { ChatInterface, ChatInterfaceProps, Message } from "./ChatInterface";
import { fn } from "storybook/test";
import { createSignal } from "solid-js";

const meta: Meta<ChatInterfaceProps> = {
  title: "Components/ChatInterface",
  component: ChatInterface,
};

export default meta;

type Story = StoryObj<ChatInterfaceProps>;

// Empty state - ready for first message
export const Empty: Story = {
  args: {
    messages: [],
    onSendMessage: fn(),
    isLoading: false,
    error: null,
    welcomeMessage: "AI Assistant Ready",
  },
};

// Simple conversation
const simpleConversation: Message[] = [
  {
    role: "user",
    content: "Hello! Can you help me set up a VPN?",
    timestamp: Date.now() - 120000, // 2 minutes ago
  },
  {
    role: "assistant",
    content:
      "Hello! I'd be happy to help you set up a VPN. We have several VPN options available including ZeroTier, WireGuard, Yggdrasil, and Mycelium. Which one would you prefer, or would you like me to explain the differences?",
    timestamp: Date.now() - 90000, // 1.5 minutes ago
  },
  {
    role: "user",
    content: "What's the difference between ZeroTier and WireGuard?",
    timestamp: Date.now() - 60000, // 1 minute ago
  },
  {
    role: "assistant",
    content: `Great question! Here are the key differences:

ZeroTier:
- Zero-configuration mesh VPN
- Works well across NATs and firewalls
- Centrally managed via ZeroTier Central
- Best for quick setup and ease of use

WireGuard:
- Modern, fast VPN protocol
- Lower overhead and better performance
- Requires manual configuration
- Best for performance-critical applications

Which one sounds better for your use case?`,
    timestamp: Date.now() - 30000, // 30 seconds ago
  },
];

export const WithMessages: Story = {
  args: {
    messages: simpleConversation,
    onSendMessage: fn(),
    isLoading: false,
    error: null,
    welcomeMessage: "AI Assistant",
  },
};

// Messages with status indicators
const messagesWithStatus: Message[] = [
  {
    role: "user",
    content: "What VPN options do I have?",
    timestamp: Date.now() - 180000,
  },
  {
    role: "assistant",
    content:
      "Let me analyze the available VPN services in your configuration...",
    timestamp: Date.now() - 170000,
    status: "analyzing",
  },
  {
    role: "assistant",
    content:
      "I found several VPN services. Let me fetch their documentation...",
    timestamp: Date.now() - 160000,
    status: "fetching",
  },
  {
    role: "assistant",
    content:
      "I've reviewed the available options. We have ZeroTier, WireGuard, Yggdrasil, and Mycelium available. Which one interests you?",
    timestamp: Date.now() - 150000,
    status: "complete",
  },
  {
    role: "user",
    content: "I'd like to use WireGuard",
    timestamp: Date.now() - 120000,
  },
  {
    role: "assistant",
    content:
      "Excellent choice! Let me configure WireGuard for you with the recommended settings...",
    timestamp: Date.now() - 110000,
    status: "reviewing",
  },
];

export const WithStatus: Story = {
  args: {
    messages: messagesWithStatus,
    onSendMessage: fn(),
    isLoading: false,
    error: null,
    welcomeMessage: "AI Assistant",
  },
};

// Loading state - waiting for AI response
export const Loading: Story = {
  args: {
    messages: [
      ...simpleConversation,
      {
        role: "user",
        content: "I'll go with ZeroTier. How do I set it up?",
        timestamp: Date.now(),
      },
    ],
    onSendMessage: fn(),
    isLoading: true,
    error: null,
    welcomeMessage: "AI Assistant",
  },
};

// Error state
export const WithError: Story = {
  args: {
    messages: simpleConversation,
    onSendMessage: fn(),
    isLoading: false,
    error:
      "Connection to AI service failed. Please check your network and try again.",
    welcomeMessage: "AI Assistant",
  },
};

// With proposed service instances
export const WithProposedInstances: Story = {
  args: {
    messages: [
      {
        role: "user",
        content: "I want to set up a VPN for my network",
        timestamp: Date.now() - 60000,
      },
      {
        role: "assistant",
        content:
          "I've analyzed your requirements and can propose the following VPN services for your setup:",
        timestamp: Date.now() - 30000,
      },
    ],
    proposedInstances: [
      {
        module: {
          name: "zerotier",
          input: "clan-core",
        },
        roles: {
          controller: {},
          peer: {},
        },
      },
      {
        module: {
          name: "wireguard",
          input: "clan-core",
        },
        roles: {
          server: {},
          client: {},
        },
      },
    ],
    onSendMessage: fn(),
    isLoading: false,
    error: null,
    welcomeMessage: "AI Service Configurator",
  },
};

// Long conversation with scrolling
const longConversation: Message[] = [
  {
    role: "user",
    content: "I need help configuring services for my clan",
    timestamp: Date.now() - 600000,
  },
  {
    role: "assistant",
    content:
      "I'd be happy to help you configure services! Let me know what kind of services you're interested in.",
    timestamp: Date.now() - 590000,
  },
  {
    role: "user",
    content: "What services are available?",
    timestamp: Date.now() - 580000,
  },
  {
    role: "assistant",
    content:
      "We have a wide range of services available including VPNs, web servers, databases, monitoring tools, and more. What type of functionality are you looking for?",
    timestamp: Date.now() - 570000,
  },
  {
    role: "user",
    content: "I want a VPN and a web server",
    timestamp: Date.now() - 560000,
  },
  {
    role: "assistant",
    content:
      "Great choices! For VPNs, we offer ZeroTier, WireGuard, Yggdrasil, and Mycelium. For web servers, we have Nginx, Apache, and Caddy. Would you like recommendations?",
    timestamp: Date.now() - 550000,
  },
  {
    role: "user",
    content: "Yes, please recommend the best options",
    timestamp: Date.now() - 540000,
  },
  {
    role: "assistant",
    content: `Based on common use cases, I'd recommend:

VPN: ZeroTier - It's the easiest to set up and works great for most scenarios.

Web Server: Caddy - Modern, automatic HTTPS, and simple configuration.

Would you like me to proceed with these options?`,
    timestamp: Date.now() - 530000,
  },
  {
    role: "user",
    content: "Sounds good! Let's do it.",
    timestamp: Date.now() - 520000,
  },
  {
    role: "assistant",
    content:
      "Excellent! I'll start configuring ZeroTier and Caddy for your clan. For ZeroTier, I'll need to know which machines should be the controller and which should be peers.",
    timestamp: Date.now() - 510000,
  },
];

export const LongConversation: Story = {
  args: {
    messages: longConversation,
    onSendMessage: fn(),
    isLoading: false,
    error: null,
    welcomeMessage: "AI Service Configurator",
    maxHeight: "400px",
  },
};

// Interactive demo with state management
export const Interactive: Story = {
  render: () => {
    const [messages, setMessages] = createSignal<Message[]>([
      {
        role: "assistant",
        content: "Hello! I'm your AI assistant. How can I help you today?",
        timestamp: Date.now(),
      },
    ]);
    const [isLoading, setIsLoading] = createSignal(false);
    const [error, setError] = createSignal<string | null>(null);

    const handleSendMessage = async (message: string) => {
      setIsLoading(true);
      setError(null);

      // Simulate API call
      await new Promise((resolve) => setTimeout(resolve, 1500));

      // Generate a simple response
      const responses = [
        "That's an interesting question! Let me help you with that.",
        "I understand. Let me provide some information about that.",
        "Great! I can help you configure that service.",
        "Excellent choice! Let's proceed with the setup.",
      ];

      const randomResponse =
        responses[Math.floor(Math.random() * responses.length)];

      const assistantMessage: Message = {
        role: "assistant",
        content: randomResponse,
        timestamp: Date.now(),
      };

      // Add user message and assistant response
      const userMessage: Message = {
        role: "user",
        content: message,
        timestamp: Date.now(),
      };

      setMessages([...messages(), userMessage, assistantMessage]);
      setIsLoading(false);
    };

    return (
      <ChatInterface
        messages={messages()}
        onSendMessage={handleSendMessage}
        isLoading={isLoading()}
        error={error()}
        welcomeMessage="Interactive AI Assistant"
        placeholder="Try asking about VPN services..."
      />
    );
  },
};

// Custom styling example
export const CustomHeight: Story = {
  args: {
    messages: simpleConversation,
    onSendMessage: fn(),
    isLoading: false,
    error: null,
    welcomeMessage: "Compact Chat",
    maxHeight: "300px",
  },
};

// Empty with custom welcome
export const CustomWelcome: Story = {
  args: {
    messages: [],
    onSendMessage: fn(),
    isLoading: false,
    error: null,
    welcomeMessage: "🤖 Clan Service Assistant v1.0",
    placeholder: "...",
  },
};
