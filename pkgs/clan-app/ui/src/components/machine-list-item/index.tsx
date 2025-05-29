import { createSignal, Setter } from "solid-js";
import { callApi, SuccessQuery } from "../../api";

import { A, useNavigate } from "@solidjs/router";
import { RndThumbnail } from "../noiseThumbnail";

import { Filter } from "../../routes/machines";
import { Typography } from "../Typography";
import "./css/index.css";
import { useClanContext } from "@/src/contexts/clan";

type Machine = SuccessQuery<"list_machines">["data"][string];

interface MachineListItemProps {
  machine: Machine;
  nixOnly?: boolean;
  setFilter: Setter<Filter>;
}

export const MachineListItem = (props: MachineListItemProps) => {
  const { machine } = props;

  return (
    <div class="machine-item">
      <A href={`/machines/${machine.name}`}>
        <div class="machine-item__thumb-wrapper">
          <div class="machine-item__thumb">
            <RndThumbnail name={machine.name} width={100} height={100} />
          </div>
          <div class="machine-item__pseudo" />
        </div>
        <header class="machine-item__header">
          <Typography
            class="text-center"
            hierarchy="body"
            size="s"
            weight="bold"
            color="primary"
          >
            {machine.name}
          </Typography>
        </header>
      </A>
    </div>
  );
};
