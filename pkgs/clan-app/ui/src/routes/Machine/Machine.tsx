import { RouteSectionProps, useNavigate } from "@solidjs/router";
import { SidebarPane } from "@/src/components/Sidebar/SidebarPane";
import { navigateToClan, useClanURI, useMachineName } from "@/src/hooks/clan";
import { Show } from "solid-js";
import { SectionGeneral } from "./SectionGeneral";
import { Machine as MachineModel, useMachineQuery } from "@/src/hooks/queries";
import { SectionTags } from "@/src/routes/Machine/SectionTags";
import client from "@api/clan/client";
import { SidebarSectionInstall } from "@/src/components/Sidebar/SidebarSectionInstall";

import styles from "./Machine.module.css";
import { SectionServices } from "@/src/routes/Machine/SectionServices";
import { SidebarSectionUpdate } from "@/src/components/Sidebar/SidebarSectionUpdate";

export const Machine = (props: RouteSectionProps) => {
  const navigate = useNavigate();
  const clanURI = useClanURI();

  const onClose = () => {
    // go back to clan route
    navigateToClan(navigate, clanURI);
  };

  const Sections = () => {
    const machineName = useMachineName();
    const machineQuery = useMachineQuery(clanURI, machineName);

    console.log("machineName", machineName);

    // we have to update the whole machine model rather than just the sub fields that were changed
    // for that reason we pass in this common submit handler to each machine sub section
    const onSubmit = async (values: Partial<MachineModel>) => {
      console.log("saving tags", values);
      const result = await client.post("set_machine", {
        body: {
          machine: {
            name: machineName,
            flake: {
              identifier: clanURI,
            },
          },
          update: {
            ...machineQuery.data?.machine,
            ...values,
          },
        },
      });

      if (result.status === "error") {
        throw new Error(result.errors[0].message);
      }

      // refresh the query
      await machineQuery.refetch();
    };

    const sectionProps = { clanURI, machineName, onSubmit, machineQuery };

    return (
      <>
        <SidebarSectionInstall
          clanURI={clanURI}
          machineName={useMachineName()}
        />
        <SidebarSectionUpdate
          clanURI={clanURI}
          machineName={useMachineName()}
        />
        <SectionGeneral {...sectionProps} />
        <SectionTags {...sectionProps} />
        <SectionServices />
      </>
    );
  };

  return (
    <Show when={useMachineName()}>
      <div class={styles.sidebarPaneContainer}>
        <SidebarPane
          title={useMachineName()}
          onClose={onClose}
          // the implementation of remote machine status in the backend needs more time to bake, so for now we remove it and
          // present the user with the ability to install or update a machines based on `installedAt` in the inventory.json
          //
          // subHeader={
          //   <Show when={useMachineName()} keyed>
          //     <SidebarMachineStatus
          //       clanURI={clanURI}
          //       machineName={useMachineName()}
          //     />
          //   </Show>
          // }
        >
          {Sections()}
        </SidebarPane>
      </div>
    </Show>
  );
};
