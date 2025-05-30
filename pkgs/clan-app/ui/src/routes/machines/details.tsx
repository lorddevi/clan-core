import { callApi, SuccessData, OperationResponse } from "@/src/api";
import {
  createForm,
  FieldValues,
  getValue,
  getValues,
  setValue,
} from "@modular-forms/solid";
import { useNavigate, useParams, useSearchParams } from "@solidjs/router";
import { useQuery, useQueryClient } from "@tanstack/solid-query";
import { createEffect, createSignal, For, Match, Show, Switch } from "solid-js";
import { activeClanURI } from "@/src/stores/clan";

import { Button } from "../../components/Button/Button";
import Icon from "@/src/components/icon";
import { TextInput } from "@/src/Form/fields/TextInput";
import Accordion from "@/src/components/accordion";
import toast from "solid-toast";
import { MachineAvatar } from "./avatar";
import { Header } from "@/src/layout/header";
import { InputLabel } from "@/src/components/inputBase";
import { FieldLayout } from "@/src/Form/fields/layout";
import { Modal } from "@/src/components/modal";
import { Typography } from "@/src/components/Typography";
import { HardwareValues, HWStep } from "./install/hardware-step";
import { DiskStep, DiskValues } from "./install/disk-step";
import { SummaryStep } from "./install/summary-step";
import cx from "classnames";
import { VarsStep, VarsValues } from "./install/vars-step";
import Fieldset from "@/src/Form/fieldset";
import {
  type FileDialogOptions,
  FileSelectorField,
} from "@/src/components/fileSelect";
import { useClanContext } from "@/src/contexts/clan";
import { machine } from "node:os";

type Machine = Extract<
  OperationResponse<"get_full_machine">,
  { status: "success" }
>["data"];

type Hardware = SuccessData<"get_hardware">;

const steps: Record<StepIdx, string> = {
  "1": "Hardware detection",
  "2": "Disk schema",
  "3": "Credentials & Data",
  "4": "Installation",
};

type StepIdx = keyof AllStepsValues;

export interface AllStepsValues extends FieldValues {
  "1": HardwareValues;
  "2": DiskValues;
  "3": VarsValues;
  "4": NonNullable<unknown>;
}

const LoadingBar = () => (
  <div
    class="h-3 w-80 overflow-hidden rounded-[3px] border-2 border-def-1"
    style={{
      background: `repeating-linear-gradient(
    45deg,
    #ccc,
    #ccc 8px,
    #eee 8px,
    #eee 16px
  )`,
      animation: "slide 25s linear infinite",
      "background-size": "200% 100%",
    }}
  ></div>
);

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
interface InstallMachineProps {
  machine: Machine;
  hardware: Hardware;
}
const InstallMachine = (props: InstallMachineProps) => {
  const curr = activeClanURI();
  const { machine, hardware } = props;
  if (!curr) {
    return <span>No Clan selected</span>;
  }

  const [formStore, { Form, Field }] = createForm<AllStepsValues>();

  const [isDone, setIsDone] = createSignal<boolean>(false);
  const [isInstalling, setIsInstalling] = createSignal<boolean>(false);
  const [progressText, setProgressText] = createSignal<string>();

  const handleInstall = async (values: AllStepsValues) => {
    console.log("Installing", values);
    const curr_uri = activeClanURI();

    const target = values["1"].target;
    const diskValues = values["2"];

    if (!curr_uri) {
      return;
    }

    setIsInstalling(true);

    // props.machine.disk_
    const shouldRunDisk =
      JSON.stringify(hardware.disk_schema?.placeholders) !==
      JSON.stringify(diskValues.placeholders);

    if (shouldRunDisk) {
      setProgressText("Setting up disk ... (1/5)");
      const disk_response = await callApi("set_machine_disk_schema", {
        machine: machine,
        placeholders: diskValues.placeholders,
        schema_name: diskValues.schema,
        force: true,
      });
    }

    setProgressText("Installing machine ... (2/5)");

    const installPromise = callApi("install_machine", {
      opts: {
        machine: machine,
        password: "",
      },
    });

    // Next step
    await sleep(10 * 1000);
    setProgressText("Building machine ... (3/5)");
    await sleep(10 * 1000);
    setProgressText("Formatting remote disk ... (4/5)");
    await sleep(10 * 1000);
    setProgressText("Copying system ... (5/5)");
    await sleep(20 * 1000);
    setProgressText("Rebooting remote system ... ");
    await sleep(10 * 1000);

    const installResponse = await installPromise;
  };

  const [step, setStep] = createSignal<StepIdx>("1");

  const handleNext = () => {
    console.log("Next");
    setStep((c) => `${+c + 1}` as StepIdx);
  };
  const handlePrev = () => {
    console.log("Next");
    setStep((c) => `${+c - 1}` as StepIdx);
  };

  const Footer = () => (
    <div class="flex justify-between p-4">
      <Button
        startIcon={<Icon icon="ArrowLeft" />}
        variant="light"
        type="button"
        onClick={handlePrev}
        disabled={step() === "1"}
      >
        Previous
      </Button>
      <Button
        endIcon={<Icon icon="ArrowRight" />}
        type="submit"
        // IMPORTANT: The step itself will try to submit and call the next step
        // onClick={(e: Event) => handleNext()}
      >
        Next
      </Button>
    </div>
  );

  return (
    <Switch
      fallback={
        <Form
          onSubmit={handleInstall}
          class="relative top-0 flex h-full flex-col gap-0"
        >
          {/* Register each step as form field */}
          {/* @ts-expect-error: object type is not statically supported */}
          <Field name="1">{(field, fieldProps) => <></>}</Field>
          {/* @ts-expect-error: object type is not statically supported */}
          <Field name="2">{(field, fieldProps) => <></>}</Field>

          {/* Modal Header */}
          <div class="select-none px-6 py-2">
            <Typography hierarchy="label" size="default">
              Install:{" "}
            </Typography>
            <Typography hierarchy="label" size="default" weight="bold">
              {machine.name}
            </Typography>
          </div>
          {/* Stepper header */}
          <div class="flex items-center justify-evenly gap-2 border py-3 bg-def-3 border-def-2">
            <For each={Object.entries(steps)}>
              {([idx, label]) => (
                <div class="flex flex-col items-center gap-3 fg-def-1">
                  <Typography
                    classList={{
                      [cx("bg-inv-4 fg-inv-1")]: idx === step(),
                      [cx("bg-def-4 fg-def-1")]: idx < step(),
                    }}
                    color="inherit"
                    hierarchy="label"
                    size="default"
                    weight="bold"
                    class="flex size-6 items-center justify-center rounded-full text-center align-middle bg-def-1"
                  >
                    <Show
                      when={idx >= step()}
                      fallback={<Icon icon="Checkmark" class="size-5" />}
                    >
                      {idx}
                    </Show>
                  </Typography>
                  <Typography
                    color="inherit"
                    hierarchy="label"
                    size="xs"
                    weight="medium"
                    class="text-center align-top fg-def-3"
                    classList={{
                      [cx("!fg-def-1")]: idx == step(),
                    }}
                  >
                    {label}
                  </Typography>
                </div>
              )}
            </For>
          </div>
          <Switch fallback={"Undefined content. This Step seems to not exist."}>
            <Match when={step() === "1"}>
              <HWStep
                machine={machine}
                handleNext={(data) => {
                  const prev = getValue(formStore, "1");
                  setValue(formStore, "1", { ...prev, ...data });
                  handleNext();
                }}
                initial={
                  getValue(formStore, "1") || {
                    targetHos: machine.deploy?.targetHost?.data?.address || "",
                    report: false,
                  }
                }
                footer={<Footer />}
              />
            </Match>
            <Match when={step() === "2"}>
              <DiskStep
                machine={machine}
                footer={<Footer />}
                handleNext={(data) => {
                  const prev = getValue(formStore, "2");
                  setValue(formStore, "2", { ...prev, ...data });
                  handleNext();
                }}
                initial={{
                  schema: hardware.disk_schema?.schema_name || "",
                  placeholders: {
                    mainDisk:
                      getValue(formStore, "2")?.placeholders.mainDisk || "",
                  },
                  initialized: !!hardware.disk_schema,
                }}
              />
            </Match>
            <Match when={step() === "3"}>
              <VarsStep
                machine={machine}
                handleNext={(data) => {
                  const prev = getValue(formStore, "3");
                  setValue(formStore, "3", { ...prev, ...data });
                  handleNext();
                }}
                initial={getValue(formStore, "3") || {}}
                footer={<Footer />}
              />
            </Match>
            <Match when={step() === "4"}>
              <SummaryStep
                machine={machine}
                handleNext={() => handleNext()}
                // @ts-expect-error: This cannot be known.
                initial={getValues(formStore)}
                footer={
                  <div class="flex justify-between p-4">
                    <Button
                      startIcon={<Icon icon="ArrowLeft" />}
                      variant="light"
                      type="button"
                      onClick={handlePrev}
                      disabled={step() === "1"}
                    >
                      Previous
                    </Button>
                    <Button startIcon={<Icon icon="Flash" />}>Install</Button>
                  </div>
                }
              />
            </Match>
          </Switch>
        </Form>
      }
    >
      <Match when={isInstalling()}>
        <div class="flex h-96 w-[40rem] flex-col fg-inv-1">
          <div class="flex w-full gap-1 p-4 bg-inv-5">
            <Typography
              color="inherit"
              hierarchy="label"
              size="default"
              weight="medium"
            >
              Install:
            </Typography>
            <Typography
              color="inherit"
              hierarchy="label"
              size="default"
              weight="bold"
            >
              {machine.name}
            </Typography>
          </div>
          <div class="flex h-full flex-col items-center gap-3 px-4 py-8 bg-inv-4 fg-inv-1">
            <Icon icon="ClanIcon" viewBox="0 0 72 89" class="size-20" />
            {isDone() && <LoadingBar />}
            <Typography
              hierarchy="label"
              size="default"
              weight="medium"
              color="inherit"
            >
              {progressText()}
            </Typography>
            <Button onClick={() => setIsInstalling(false)}>Cancel</Button>
          </div>
        </div>
      </Match>
    </Switch>
  );
};

interface MachineFormInterface extends FieldValues {
  machine: Machine;
  hardware: Hardware;
  sshKeys?: File[];
}

interface MachineDetailsProps {
  initialData: MachineFormInterface;
}

const MachineForm = (props: MachineDetailsProps) => {
  const [formStore, { Form, Field }] =
    // TODO: retrieve the correct initial values from API
    createForm<MachineFormInterface>({
      initialValues: props.initialData,
    });

  const targetHostUser = () =>
    getValue(formStore, "machine.deploy.targetHost.data.user");
  const targetHostAddress = () =>
    getValue(formStore, "machine.deploy.targetHost.data.address");
  const sshKeys = () => getValue(formStore, "sshKeys");
  const machineName = () =>
    getValue(formStore, "machine.name") || props.initialData.machine.name;

  const [installModalOpen, setInstallModalOpen] = createSignal(false);

  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { activeClanURI } = useClanContext();

  const handleSubmit = async (values: MachineFormInterface) => {
    console.log("submitting", values);

    const curr_uri = activeClanURI();
    if (!curr_uri) {
      return;
    }
    const targetUser = targetHostUser();
    const targetAddress = targetHostAddress();
    const machine_name = machineName();

    if (!targetUser || !targetAddress) {
      console.error("Target host is required");
      return;
    }
    const sshKey: string | null = sshKeys()?.[0]?.name || null;
    const formmachine: Machine = {
      ...props.initialData.machine,
      deploy: {
        targetHost: {
          data: {
            address: targetAddress,
            user: targetUser,
            private_key: sshKey,
            command_prefix: machine_name,
          },
          source: "override",
        },
      },
    };

    const machine_response = await callApi("update_machine_conf", {
      machine: formmachine,
    });

    if (machine_response.status === "error") {
      return;
    }
    await queryClient.invalidateQueries({
      queryKey: [curr_uri, "machine", machineName(), "get_machine_details"],
    });

    toast.success("Machine updated successfully");
    return null;
  };

  const generatorsQuery = useQuery(() => ({
    queryKey: [activeClanURI(), machineName(), "generators"],
    queryFn: async () => {
      const machine_name = machineName();
      const base_dir = activeClanURI();
      if (!machine_name || !base_dir) {
        return [];
      }
      const result = await callApi("get_generators_closure", {
        base_dir: base_dir,
        machine_name: machine_name,
      });
      if (result.status === "error") throw new Error("Failed to fetch data");
      return result.data;
    },
  }));

  const handleUpdateButton = async () => {
    await generatorsQuery.refetch();

    if (
      generatorsQuery.data?.some((generator) => generator.prompts?.length !== 0)
    ) {
      navigate(`/machines/${machineName()}/vars?action=update`);
    } else {
      handleUpdate();
    }
  };

  const [isUpdating, setIsUpdating] = createSignal(false);

  const handleUpdate = async () => {
    if (isUpdating()) {
      return;
    }
    const curr_uri = activeClanURI();
    if (!curr_uri) {
      return;
    }
    const machine_name = machineName();
    if (!machine_name) {
      console.error("Machine is required");
      return;
    }

    if (!props.initialData.machine.deploy?.targetHost) {
      console.error(
        "Machine does not have a target host. Specify where the machine should be deployed.",
      );
      return;
    }

    setIsUpdating(true);
    const r = await callApi("deploy_machine", {
      machine: props.initialData.machine,
    });
  };

  createEffect(() => {
    const action = searchParams.action;
    console.log({ action });
    if (action === "update") {
      setSearchParams({ action: undefined });
      handleUpdate();
    }
  });

  return (
    <>
      <div class="flex flex-col gap-6">
        <div class="sticky top-0 flex items-center justify-end gap-2 border-b border-secondary-100 bg-secondary-50 px-4 py-2">
          <div class="flex items-center gap-3">
            <div class="w-fit" data-tip="Machine must be online">
              {/* <Button
                class="w-full"
                size="s"
                // disabled={!online()}
                onClick={() => {
                  setInstallModalOpen(true);
                }}
                endIcon={<Icon icon="Flash" />}
              >
                Install
              </Button> */}
            </div>
            {/* <Typography hierarchy="label" size="default">
              Installs the system for the first time. Used to bootstrap the
              remote device.
            </Typography> */}
          </div>
          <div class="flex items-center gap-3">
            <div class="button-group flex">
              <Button
                variant="light"
                class="w-full"
                size="s"
                onClick={() => {
                  setInstallModalOpen(true);
                }}
                endIcon={<Icon size={14} icon="Flash" />}
              >
                Install
              </Button>
              <Button
                variant="light"
                class="w-full"
                size="s"
                onClick={() => handleUpdateButton()}
                endIcon={<Icon size={12} icon="Update" />}
              >
                Update
              </Button>
              <Button
                variant="light"
                class="w-full"
                size="s"
                onClick={() => {
                  navigate(`/machines/${machineName()}/vars`);
                }}
                endIcon={<Icon size={12} icon="Folder" />}
              >
                Credentials
              </Button>
            </div>
            <div class=" w-fit" data-tip="Machine must be online"></div>
            {/* <Typography hierarchy="label" size="default">
              Update the system if changes should be synced after the
              installation process.
            </Typography> */}
          </div>
        </div>
        <div class="p-4">
          <span class="mb-2 flex w-full justify-center">
            <MachineAvatar name={machineName()} />
          </span>
          <Form
            onSubmit={handleSubmit}
            class="mx-auto flex w-full max-w-2xl flex-col gap-y-6"
          >
            <Fieldset legend="General">
              <Field name="machine.name">
                {(field, props) => (
                  <TextInput
                    inputProps={props}
                    label="Name"
                    value={field.value ?? ""}
                    error={field.error}
                    class="col-span-2"
                    required
                  />
                )}
              </Field>
              <Field name="machine.description">
                {(field, props) => (
                  <TextInput
                    inputProps={props}
                    label="Description"
                    value={field.value ?? ""}
                    error={field.error}
                    class="col-span-2"
                  />
                )}
              </Field>
              <Field name="machine.tags" type="string[]">
                {(field, props) => (
                  <div class="flex items-center gap-4">
                    <Typography hierarchy="label" size="default" weight="bold">
                      Tags{" "}
                    </Typography>
                    <For each={field.value}>
                      {(tag) => (
                        <span class="mx-2 w-fit rounded-full px-3 py-0.5 bg-inv-4 fg-inv-1">
                          <Typography
                            hierarchy="label"
                            size="s"
                            inverted={true}
                          >
                            {tag}
                          </Typography>
                        </span>
                      )}
                    </For>
                  </div>
                )}
              </Field>
            </Fieldset>

            <Fieldset legend="Hardware">
              <Field name="hardware.hw_config">
                {(field, props) => (
                  <FieldLayout
                    label={<InputLabel>Hardware Configuration</InputLabel>}
                    field={<span>{field.value || "None"}</span>}
                  />
                )}
              </Field>
              <hr />
              <Field name="hardware.disk_schema.schema_name">
                {(field, props) => (
                  <>
                    <FieldLayout
                      label={<InputLabel>Disk schema</InputLabel>}
                      field={<span>{field.value || "None"}</span>}
                    />
                  </>
                )}
              </Field>
            </Fieldset>

            <Accordion title="Connection Settings">
              <Fieldset>
                <Field name="machine.deploy.targetHost.data.user">
                  {(field, props) => (
                    <TextInput
                      inputProps={props}
                      label="Target Host User"
                      value={field.value ?? ""}
                      error={field.error}
                      class="col-span-2"
                      required
                    />
                  )}
                </Field>
                <Field name="machine.deploy.targetHost.data.address">
                  {(field, props) => (
                    <TextInput
                      inputProps={props}
                      label="Target Host Address"
                      value={field.value ?? ""}
                      error={field.error}
                      class="col-span-2"
                      required
                    />
                  )}
                </Field>
                <FileSelectorField
                  Field={Field}
                  of={Array<File>}
                  multiple={true}
                  name="sshKeys" // Corresponds to FlashFormValues.sshKeys
                  label="SSH Private Key"
                  description="Provide your SSH private key for secure, passwordless connections."
                  fileDialogOptions={
                    {
                      title: "Select SSH Keys",
                      initial_folder: "~/.ssh",
                    } as FileDialogOptions
                  }
                  // You could add custom validation via modular-forms 'validate' prop on CustomFileField if needed
                  // e.g. validate={[required("At least one SSH key is required.")]}
                  // This would require CustomFileField to accept and pass `validate` to its internal `Field`.
                />
              </Fieldset>
            </Accordion>

            {
              <footer class="flex justify-end gap-y-3 border-t border-secondary-200 pt-5">
                <Button
                  type="submit"
                  disabled={formStore.submitting || !formStore.dirty}
                >
                  Update edits
                </Button>
              </footer>
            }
          </Form>
        </div>
      </div>

      <Modal
        title={`Install machine`}
        open={installModalOpen()}
        handleClose={() => setInstallModalOpen(false)}
        class="min-w-[600px]"
      >
        <InstallMachine
          machine={props.initialData.machine}
          hardware={props.initialData.hardware}
        />
      </Modal>
    </>
  );
};

export const MachineDetails = () => {
  const params = useParams();

  const hardwareQuery = useQuery(() => ({
    queryKey: [activeClanURI(), "machine", params.id],
    queryFn: async () => {
      const curr = activeClanURI();

      if (curr) {
        const pmachine = await callApi("get_partial_machine", {
          name: params.id,
          flake: {
            identifier: curr,
          },
          inv: null,
        });
        if (pmachine.status === "error")
          throw new Error("Failed to fetch data");
        const machineResult = await callApi("get_full_machine", {
          pmachine: pmachine.data,
        });
        if (machineResult.status === "error")
          throw new Error("Failed to fetch data");

        const result = await callApi("get_hardware", {
          machine: machineResult.data,
        });
        if (result.status === "error") throw new Error("Failed to fetch data");
        return { hardware: result.data, machine: machineResult.data };
      }
    },
  }));

  return (
    <>
      <Header title={`${params.id} machine`} showBack />
      <Show when={hardwareQuery.data} fallback={<span class=""></span>}>
        {(data) => (
          <>
            <MachineForm initialData={data()} />
          </>
        )}
      </Show>
    </>
  );
};
