import type { Meta, StoryObj } from "storybook-solidjs-vite";
import {
  createMemoryHistory,
  MemoryRouter,
  RouteDefinition,
} from "@solidjs/router";
import { QueryClient, QueryClientProvider } from "@tanstack/solid-query";
import { ApiClient, ApiClientProvider } from "@/src/hooks/ApiClient";
import {
  OperationNames,
  OperationResponse,
  SuccessQuery,
} from "@/src/hooks/api";
import { UpdateModal } from "./UpdateMachine";

type ResultDataMap = {
  [K in OperationNames]: SuccessQuery<K>["data"];
};

const mockClient: ApiClient = {
  get: async <K extends OperationNames>(name: K) => {
    return mockResponse(name);
  },
  post: async <K extends OperationNames>(name: K) => {
    return mockResponse(name);
  },
};

function mockResponse<K extends OperationNames>(name: K): OperationResponse<K> {
  // TODO: Make this configurable for every story
  const resultData: Partial<ResultDataMap> = {
    get_generators: [
      {
        name: "funny.gritty",
        prompts: [
          {
            name: "gritty.name",
            description: "Name of the gritty",
            prompt_type: "line",
            display: {
              helperText: null,
              label: "(1) Name",
              group: "User",
              required: true,
            },
          },
          {
            name: "gritty.foo",
            description: "Name of the gritty",
            prompt_type: "line",
            display: {
              helperText: null,
              label: "(2) Password",
              group: "Root",
              required: true,
            },
          },
          {
            name: "gritty.bar",
            description: "Name of the gritty",
            prompt_type: "line",
            display: {
              helperText: null,
              label: "(3) Gritty",
              group: "Root",
              required: true,
            },
          },
        ],
      },
      {
        name: "funny.dodo",
        prompts: [
          {
            name: "gritty.name",
            description: "Name of the gritty",
            prompt_type: "line",
            display: {
              helperText: null,
              label: "(4) Name",
              group: "User",
              required: true,
            },
          },
          {
            name: "gritty.foo",
            description: "Name of the gritty",
            prompt_type: "line",
            display: {
              helperText: null,
              label: "(5) Password",
              group: "Lonely",
              required: true,
            },
          },
          {
            name: "gritty.bar",
            description: "Name of the gritty",
            prompt_type: "line",
            display: {
              helperText: null,
              label: "(6) Batty",
              group: "Root",
              required: true,
            },
          },
        ],
      },
    ],
    run_generators: null,
    run_machine_update: null,
  };

  const status = name === "run_machine_update" ? "error" : "success";

  return {
    op_key: "1",
    status: status,
    errors: [
      {
        message: "Mock error message",
        description: "This is a more detailed description of the mock error.",
      },
    ],
    data: resultData[name],
  } as OperationResponse<K>;
}

const meta: Meta<typeof UpdateModal> = {
  title: "workflows/update",
  component: UpdateModal,
  decorators: [
    (Story) => {
      const Routes: RouteDefinition[] = [
        {
          path: "/clans/:clanURI",
          component: () => (
            <div class="w-[600px]">
              <Story />
            </div>
          ),
        },
      ];
      const history = createMemoryHistory();
      history.set({ value: "/clans/dGVzdA==", replace: true });

      const queryClient = new QueryClient();

      return (
        <ApiClientProvider client={mockClient}>
          <QueryClientProvider client={queryClient}>
            <MemoryRouter
              root={(props) => {
                console.debug("Rendering MemoryRouter root with props:", props);
                return props.children;
              }}
              history={history}
            >
              {Routes}
            </MemoryRouter>
          </QueryClientProvider>
        </ApiClientProvider>
      );
    },
  ],
};

export default meta;

type Story = StoryObj<typeof UpdateModal>;

export const Init: Story = {
  args: {
    open: true,
    machineName: "Jon",
  },
};
export const Address: Story = {
  args: {
    open: true,
    machineName: "Jon",
    initialStep: "update:address",
  },
};
export const UpdateProgress: Story = {
  args: {
    open: true,
    machineName: "Jon",
    initialStep: "update:progress",
  },
};
