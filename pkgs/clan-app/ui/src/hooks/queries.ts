import {
  QueryClient,
  useQueries,
  useQuery,
  UseQueryResult,
} from "@tanstack/solid-query";
import { SuccessData } from "./api";
import { encodeBase64 } from "@/src/hooks/clan";
import { useApiClient } from "./ApiClient";
import { experimental_createQueryPersister } from "@tanstack/solid-query-persist-client";
import { ClanDetailsStore } from "@/src/stores/clanDetails";

export interface ClanDetails {
  uri: string;
  details: SuccessData<"get_clan_details">;
  fieldsSchema: SuccessData<"get_clan_details_schema">;
}

type Tags = SuccessData<"list_tags">;
export type Machine = SuccessData<"get_machine">;

type MachineState = SuccessData<"get_machine_state">;
export type MachineStatus = MachineState["status"];

type ListMachines = SuccessData<"list_machines">;
type MachineDetails = SuccessData<"get_machine_details">;

type ListServiceModules = SuccessData<"list_service_modules">;
export type ListServiceInstances = SuccessData<"list_service_instances">;

export interface MachineDetail {
  tags: Tags;
  machine: Machine;
  fieldsSchema: SuccessData<"get_machine_fields_schema">;
}

export type MachinesQueryResult = UseQueryResult<ListMachines>;
type ClanListQueryResult = UseQueryResult<ClanDetails>[];

export const DefaultQueryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
    },
  },
});

export type MachinesQuery = ReturnType<typeof useMachinesQuery>;
export const useMachinesQuery = (clanURI: string) => {
  const client = useApiClient();

  return useQuery<ListMachines>(() => ({
    queryKey: [...clanKey(clanURI), "machines"],
    queryFn: async () => {
      const result = await client.post("list_machines", {
        body: {
          flake: {
            identifier: clanURI,
          },
        },
      });
      if (result.status === "error") {
        console.error("Error fetching machines:", result.errors);
        return {};
      }
      return result.data;
    },
  }));
};

const machineKey = (clanUri: string, machineName: string) => [
  ...clanKey(clanUri),
  "machine",
  encodeBase64(machineName),
];

export const useMachineQuery = (clanURI: string, machineName: string) => {
  const client = useApiClient();
  return useQuery<MachineDetail>(() => ({
    queryKey: [machineKey(clanURI, machineName)],
    queryFn: async () => {
      const [tags, machine, writeSchema] = await Promise.all([
        client.post("list_tags", {
          body: {
            flake: {
              identifier: clanURI,
            },
          },
        }),
        client.post("get_machine", {
          body: {
            name: machineName,
            flake: {
              identifier: clanURI,
            },
          },
        }),
        client.post("get_machine_fields_schema", {
          body: {
            machine: {
              name: machineName,
              flake: {
                identifier: clanURI,
              },
            },
          },
        }),
      ]);

      if (tags.status === "error") {
        throw new Error("Error fetching tags: " + tags.errors[0].message);
      }

      if (machine.status === "error") {
        throw new Error("Error fetching machine: " + machine.errors[0].message);
      }

      if (writeSchema.status === "error") {
        throw new Error(
          "Error fetching machine fields schema: " +
            writeSchema.errors[0].message,
        );
      }

      return {
        tags: tags.data,
        machine: machine.data,
        fieldsSchema: writeSchema.data,
      };
    },
  }));
};

export type TagsQuery = ReturnType<typeof useTags>;
export const useTags = (clanURI: string) => {
  const client = useApiClient();
  return useQuery(() => ({
    queryKey: [...clanKey(clanURI), "tags"],
    queryFn: async () => {
      const result = await client.post("list_tags", {
        body: {
          flake: {
            identifier: clanURI,
          },
        },
      });

      if (result.status === "error") {
        throw new Error("Error fetching tags: " + result.errors[0].message);
      }
      return result.data;
    },
  }));
};

export const useMachineStateQuery = (clanURI: string, machineName: string) => {
  const client = useApiClient();
  return useQuery<MachineState>(() => ({
    queryKey: [...machineKey(clanURI, machineName), "state"],
    queryFn: async () => {
      const result = await client.post("get_machine_state", {
        body: {
          machine: {
            name: machineName,
            flake: {
              identifier: clanURI,
            },
          },
        },
      });

      if (result.status === "error") {
        throw new Error(
          "Error fetching machine status: " + result.errors[0].message,
        );
      }

      return result.data;
    },
  }));
};

const useServiceModulesQuery = (clanURI: string) => {
  const client = useApiClient();

  return useQuery<ListServiceModules>(() => ({
    queryKey: [...clanKey(clanURI), "service_modules"],
    queryFn: async () => {
      const result = await client.post("list_service_modules", {
        body: {
          flake: {
            identifier: clanURI,
          },
        },
      });

      if (result.status === "error") {
        throw new Error(
          "Error fetching service modules: " + result.errors[0].message,
        );
      }

      return result.data;
    },
  }));
};

export const useServiceInstancesQuery = (clanURI: string) => {
  const client = useApiClient();

  return useQuery<ListServiceInstances>(() => ({
    queryKey: [...clanKey(clanURI), "service_instances"],
    queryFn: async () => {
      const result = await client.post("list_service_instances", {
        body: {
          flake: {
            identifier: clanURI,
          },
        },
      });

      if (result.status === "error") {
        throw new Error(
          "Error fetching service instances: " + result.errors[0].message,
        );
      }

      return result.data;
    },
  }));
};

const useMachineDetailsQuery = (clanURI: string, machineName: string) => {
  const client = useApiClient();
  return useQuery<MachineDetails>(() => ({
    queryKey: [machineKey(clanURI, machineName), "details"],
    queryFn: async () => {
      const result = await client.post("get_machine_details", {
        body: {
          machine: {
            name: machineName,
            flake: {
              identifier: clanURI,
            },
          },
        },
      });

      if (result.status === "error") {
        throw new Error(
          "Error fetching machine details: " + result.errors[0].message,
        );
      }

      return result.data;
    },
  }));
};

const ClanDetailsPersister = experimental_createQueryPersister({
  storage: ClanDetailsStore,
});

export const useClanDetailsQuery = (clanURI: string) => {
  const client = useApiClient();
  return useQuery<ClanDetails>(() => ({
    queryKey: [...clanKey(clanURI), "details"],
    persister: ClanDetailsPersister.persisterFn,
    queryFn: async () => {
      const args = {
        flake: {
          identifier: clanURI,
        },
      };

      const [details, schema] = await Promise.all([
        client.post("get_clan_details", { body: args }),
        client.post("get_clan_details_schema", {
          body: {
            flake: {
              identifier: clanURI,
            },
          },
        }),
      ]);

      if (details.status === "error") {
        throw new Error(
          "Error fetching clan details: " + details.errors[0].message,
        );
      }

      if (schema.status === "error") {
        throw new Error(
          "Error fetching clan details schema: " + schema.errors[0].message,
        );
      }

      return {
        uri: clanURI,
        details: details.data!,
        fieldsSchema: schema.data,
      };
    },
  }));
};

export const useClanListQuery = (
  clanURIs: string[],
  activeClanURI?: string,
): ClanListQueryResult => {
  const client = useApiClient();

  return useQueries(() => ({
    queries: clanURIs.map((clanURI) => {
      // @BMG: Is duplicating query key intentional?
      const queryKey = [...clanKey(clanURI), "details"];

      return {
        // eslint-disable-next-line @tanstack/query/exhaustive-deps
        queryKey,
        persister: ClanDetailsPersister.persisterFn,
        queryFn: async () => {
          // we only perform a request for the active clan
          // for all others we load the cached query state
          // this is due to how expensive it currently is to evaluate a flake for clan details
          // it also helps when a clan folder has been moved/renamed
          if (clanURI != activeClanURI) {
            const cached = DefaultQueryClient.getQueryCache().find({
              queryKey,
            });

            if (cached?.state?.data) {
              return cached.state.data;
            }
          }

          const args = {
            flake: {
              identifier: clanURI,
            },
          };

          const [details, schema] = await Promise.all([
            client.post("get_clan_details", { body: args }),
            client.post("get_clan_details_schema", {
              body: {
                flake: {
                  identifier: clanURI,
                },
              },
            }),
          ]);

          if (details.status === "error") {
            throw new Error(
              "Error fetching clan details: " + details.errors[0].message,
            );
          }

          if (schema.status === "error") {
            throw new Error(
              "Error fetching clan details schema: " + schema.errors[0].message,
            );
          }

          return {
            uri: clanURI,
            details: details.data,
            fieldsSchema: schema.data,
          };
        },
      };
    }),
  }));
};

type MachineFlashOptions = SuccessData<"get_machine_flash_options">;
type MachineFlashOptionsQuery = UseQueryResult<MachineFlashOptions>;

const useMachineFlashOptions = (): MachineFlashOptionsQuery => {
  const client = useApiClient();
  return useQuery<MachineFlashOptions>(() => ({
    queryKey: ["flash_options"],
    queryFn: async () => {
      const result = await client.post("get_machine_flash_options", {
        body: {},
      });

      if (result.status === "error") {
        // todo should we create some specific error types?
        console.error("Error fetching clan details:", result.errors);
        throw new Error(result.errors[0].message);
      }

      return result.data;
    },
  }));
};

type SystemStorageOptions = SuccessData<"list_system_storage_devices">;
type SystemStorageOptionsQuery = UseQueryResult<SystemStorageOptions>;

export const useSystemStorageOptions = (): SystemStorageOptionsQuery => {
  const client = useApiClient();
  return useQuery<SystemStorageOptions>(() => ({
    queryKey: ["system", "storage_devices"],
    queryFn: async () => {
      const result = await client.post("list_system_storage_devices", {
        body: {},
      });

      if (result.status === "error") {
        // todo should we create some specific error types?
        console.error("Error fetching clan details:", result.errors);
        throw new Error(result.errors[0].message);
      }

      return result.data;
    },
  }));
};

type MachineHardwareSummary = SuccessData<"get_machine_hardware_summary">;
type MachineHardwareSummaryQuery = UseQueryResult<MachineHardwareSummary>;

export const useMachineHardwareSummary = (
  clanUri: string,
  machineName: string,
): MachineHardwareSummaryQuery => {
  const client = useApiClient();
  return useQuery<MachineHardwareSummary>(() => ({
    queryKey: [
      "clans",
      encodeBase64(clanUri),
      "machines",
      machineName,
      "hardware_summary",
    ],
    queryFn: async () => {
      const result = await client.post("get_machine_hardware_summary", {
        body: {
          machine: {
            flake: {
              identifier: clanUri,
            },
            name: machineName,
          },
        },
      });

      if (result.status === "error") {
        // todo should we create some specific error types?
        console.error("Error fetching clan details:", result.errors);
        throw new Error(result.errors[0].message);
      }

      return result.data;
    },
  }));
};

type MachineDiskSchema = SuccessData<"get_machine_disk_schemas">;
type MachineDiskSchemaQuery = UseQueryResult<MachineDiskSchema>;

export const useMachineDiskSchemas = (
  clanUri: string,
  machineName: string,
): MachineDiskSchemaQuery => {
  const client = useApiClient();
  return useQuery<MachineDiskSchema>(() => ({
    queryKey: [
      "clans",
      encodeBase64(clanUri),
      "machines",
      machineName,
      "disk_schemas",
    ],
    queryFn: async () => {
      const result = await client.post("get_machine_disk_schemas", {
        body: {
          machine: {
            flake: {
              identifier: clanUri,
            },
            name: machineName,
          },
        },
      });

      if (result.status === "error") {
        // todo should we create some specific error types?
        console.error("Error fetching clan details:", result.errors);
        throw new Error(result.errors[0].message);
      }

      return result.data;
    },
  }));
};

export type MachineGenerators = SuccessData<"get_generators">;
type MachineGeneratorsQuery = UseQueryResult<MachineGenerators>;

export const useMachineGenerators = (
  clanUri: string,
  machineName: string,
): MachineGeneratorsQuery => {
  const client = useApiClient();
  return useQuery<MachineGenerators>(() => ({
    queryKey: [
      "clans",
      encodeBase64(clanUri),
      "machines",
      machineName,
      "generators",
    ],
    queryFn: async () => {
      const result = await client.post("get_generators", {
        body: {
          machines: [
            {
              name: machineName,
              flake: {
                identifier: clanUri,
              },
            },
          ],
          full_closure: true, // TODO: Make this configurable
          // TODO: Make this configurable
          include_previous_values: true,
        },
      });

      if (result.status === "error") {
        // todo should we create some specific error types?
        console.error("Error fetching clan details:", result.errors);
        throw new Error(result.errors[0].message);
      }

      return result.data;
    },
  }));
};

type ServiceModulesQuery = ReturnType<typeof useServiceModules>;
export type ServiceModules = SuccessData<"list_service_modules">;
export const useServiceModules = (clanUri: string) => {
  const client = useApiClient();
  return useQuery(() => ({
    queryKey: [...clanKey(clanUri), "service_modules"],
    queryFn: async () => {
      const result = await client.post("list_service_modules", {
        body: {
          flake: {
            identifier: clanUri,
          },
        },
      });

      if (result.status === "error") {
        // todo should we create some specific error types?
        console.error("Error fetching clan details:", result.errors);
        throw new Error(result.errors[0].message);
      }

      return result.data;
    },
  }));
};

export const clanKey = (clanUri: string) => ["clans", encodeBase64(clanUri)];

export type ServiceInstancesQuery = ReturnType<typeof useServiceInstances>;
type ServiceInstances = SuccessData<"list_service_instances">;
export const useServiceInstances = (clanUri: string) => {
  const client = useApiClient();
  return useQuery(() => ({
    queryKey: [...clanKey(clanUri), "service_instances"],
    queryFn: async () => {
      const result = await client.post("list_service_instances", {
        body: {
          flake: {
            identifier: clanUri,
          },
        },
      });

      if (result.status === "error") {
        // todo should we create some specific error types?
        console.error("Error fetching clan details:", result.errors);
        throw new Error(result.errors[0].message);
      }

      return result.data;
    },
  }));
};
