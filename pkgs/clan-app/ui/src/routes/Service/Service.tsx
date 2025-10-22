import { RouteSectionProps, useNavigate } from "@solidjs/router";
import { useClanContext } from "@/src/routes/Clan/Clan";
import { ServiceWorkflow, TagType } from "@/src/workflows/Service/Service";
import {
  SubmitServiceHandler,
  roleConfigToTags,
} from "@/src/workflows/Service/models";
import { buildClanPath } from "@/src/hooks/clan";
import { useApiClient } from "@/src/hooks/ApiClient";
import { useQueryClient } from "@tanstack/solid-query";
import { clanKey, useMachinesQuery } from "@/src/hooks/queries";
import { createMemo, onMount } from "solid-js";

export const Service = (props: RouteSectionProps) => {
  const ctx = useClanContext();

  const navigate = useNavigate();

  const client = useApiClient();

  const queryClient = useQueryClient();

  const machinesQuery = useMachinesQuery(ctx.clanURI);

  // Get proposed instance from navigation state if it exists
  const locationState = props.location.state as
    | {
        proposedInstance?: {
          module: { name: string; input?: string | null };
          roles?: Record<
            string,
            {
              machines?: Record<string, unknown>;
              tags?: Record<string, unknown>;
            }
          >;
        };
      }
    | undefined;
  const proposedInstance = locationState?.proposedInstance;

  // Convert LLM's role format to ServiceWorkflow's TagType[] format
  const convertedRoles = createMemo(() => {
    if (!proposedInstance?.roles || !machinesQuery.data) return undefined;

    const converted: Record<string, TagType[]> = {};

    Object.entries(proposedInstance.roles).forEach(([roleName, roleConfig]) => {
      const machineNames = Object.keys(roleConfig.machines || {});
      const tagNames = Object.keys(roleConfig.tags || {});

      converted[roleName] = roleConfigToTags(
        machineNames,
        tagNames,
        machinesQuery.data,
      );
    });

    console.log("[Service] Converted roles for ServiceWorkflow:", converted);
    return converted;
  });

  onMount(() => {
    ctx.setWorldMode("service");
    if (proposedInstance) {
      console.log(
        "[Service] Received proposed instance from LLM:",
        proposedInstance,
      );
    }
  });

  const handleClose = () => {
    console.log("Service closed, navigating back");
    navigate(buildClanPath(ctx.clanURI), { replace: true });
    ctx.setWorldMode("select");
  };

  const handleSubmit: SubmitServiceHandler = async (instance, action) => {
    let call;
    if (action === "update") {
      call = client.fetch("set_service_instance", {
        flake: {
          identifier: ctx.clanURI,
        },
        instance_ref: instance.name,
        roles: instance.roles,
      });
    } else {
      call = client.fetch("create_service_instance", {
        flake: {
          identifier: ctx.clanURI,
        },
        module_ref: instance.module,
        roles: instance.roles,
      });
    }

    const result = await call.result;

    if (result.status === "error") {
      console.error("Error creating service instance", result.errors);
    }

    queryClient.invalidateQueries({
      queryKey: clanKey(ctx.clanURI),
    });

    handleClose();
  };

  return (
    <ServiceWorkflow
      handleSubmit={handleSubmit}
      onClose={handleClose}
      initialStore={
        convertedRoles()
          ? {
              roles: convertedRoles(),
            }
          : undefined
      }
    />
  );
};
