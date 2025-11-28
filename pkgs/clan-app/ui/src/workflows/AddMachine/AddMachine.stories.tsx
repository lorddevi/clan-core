import type { Meta, StoryObj } from "storybook-solidjs-vite";
import { AddMachine } from "@/src/workflows/AddMachine/AddMachine";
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
    list_machines: {
      pandora: {
        data: {
          name: "pandora",
        },
      },
      enceladus: {
        data: {
          name: "enceladus",
        },
      },
      dione: {
        data: {
          name: "dione",
        },
      },
    },
  };

  return {
    op_key: "1",
    status: "success",
    data: resultData[name],
  } as OperationResponse<K>;
}

const meta: Meta<typeof AddMachine> = {
  title: "workflows/add-machine",
  component: AddMachine,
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

type Story = StoryObj<typeof AddMachine>;

export const General: Story = {
  args: {},
};

export const Host: Story = {
  args: {
    initialStep: "host",
  },
};

export const Tags: Story = {
  args: {
    initialStep: "tags",
  },
};

export const Progress: Story = {
  args: {
    initialStep: "progress",
  },
};
