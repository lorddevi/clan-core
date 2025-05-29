import { callApi, OperationResponse } from "@/src/api";
import { Button } from "../../../components/Button/Button";
import Icon from "@/src/components/icon";
import { InputError, InputLabel } from "@/src/components/inputBase";
import { FieldLayout } from "@/src/Form/fields/layout";
import {
  createForm,
  FieldValues,
  getValue,
  required,
  setValue,
  submit,
  SubmitHandler,
  validate,
} from "@modular-forms/solid";
import { createEffect, createSignal, JSX, Match, Switch } from "solid-js";
import { TextInput } from "@/src/Form/fields";
import { useQuery } from "@tanstack/solid-query";
import { Badge } from "@/src/components/badge";
import { Group } from "@/src/components/group";
import {
  type FileDialogOptions,
  FileSelectorField,
} from "@/src/components/fileSelect";
import { useClanContext } from "@/src/contexts/clan";

type Machine = Extract<
  OperationResponse<"get_full_machine">,
  { status: "success" }
>["data"];

export type HardwareValues = FieldValues & {
  report: boolean;
};

export interface StepProps<T> {
  machine: Machine;
  handleNext: (data: T) => void;
  footer: JSX.Element;
  initial?: T;
}
export const HWStep = (props: StepProps<HardwareValues>) => {
  const [formStore, { Form, Field }] = createForm<HardwareValues>({
    initialValues: (props.initial as HardwareValues) || {},
  });

  const handleSubmit: SubmitHandler<HardwareValues> = async (values, event) => {
    console.log("Submit Hardware", { values });
    const valid = await validate(formStore);
    console.log("Valid", valid);
    if (!valid) return;
    props.handleNext(values);
  };

  const [isGenerating, setIsGenerating] = createSignal(false);

  const hwReportQuery = useQuery(() => ({
    queryKey: [props.machine, "hw_report"],
    queryFn: async () => {
      const result = await callApi("show_machine_hardware_config", {
        machine: props.machine,
      });
      if (result.status === "error") throw new Error("Failed to fetch data");
      return result.data;
    },
  }));
  // Workaround to set the form state
  createEffect(() => {
    const report = hwReportQuery.data;
    if (report === "nixos-facter" || report === "nixos-generate-config") {
      setValue(formStore, "report", true);
    }
  });

  const { activeClanURI } = useClanContext();

  const generateReport = async (e: Event) => {
    const curr_uri = activeClanURI();
    if (!curr_uri) return;

    if (!props.machine.deploy?.targetHost) {
      console.error("Target host is required");
      return;
    }

    const r = await callApi("generate_machine_hardware_info", {
      opts: {
        machine: props.machine,
        backend: "nixos-facter",
      },
    });

    // TODO: refresh the machine details

    hwReportQuery.refetch();
    submit(formStore);
  };

  return (
    <Form onSubmit={handleSubmit} class="flex flex-col gap-6">
      <div class="max-h-[calc(100vh-20rem)] overflow-y-scroll">
        <div class="flex h-full flex-col gap-6 p-4">
          <Group>
            <Field
              name="report"
              type="boolean"
              validate={required("Report must be generated")}
            >
              {(field, fieldProps) => (
                <FieldLayout
                  error={field.error && <InputError error={field.error} />}
                  label={
                    <InputLabel
                      required
                      help="Detect hardware specific drivers from target ip"
                    >
                      Hardware report
                    </InputLabel>
                  }
                  field={
                    <Switch>
                      <Match when={hwReportQuery.isLoading}>
                        <div>Loading...</div>
                      </Match>
                      <Match when={hwReportQuery.error}>
                        <div>Error...</div>
                      </Match>
                      <Match when={hwReportQuery.data}>
                        {(data) => (
                          <>
                            <Switch>
                              <Match when={data() === "none"}>
                                <Badge color="red" icon="Attention">
                                  No report
                                </Badge>
                                <Button
                                  variant="ghost"
                                  disabled={isGenerating()}
                                  startIcon={<Icon icon="Report" />}
                                  class="w-full"
                                  onClick={generateReport}
                                >
                                  Run hardware detection
                                </Button>
                              </Match>
                              <Match when={data() === "nixos-facter"}>
                                <Badge color="primary" icon="Checkmark">
                                  Report detected
                                </Badge>
                                <Button
                                  variant="ghost"
                                  disabled={isGenerating()}
                                  startIcon={<Icon icon="Report" />}
                                  class="w-full"
                                  onClick={generateReport}
                                >
                                  Re-run hardware detection
                                </Button>
                              </Match>
                              <Match when={data() === "nixos-generate-config"}>
                                <Badge color="primary" icon="Checkmark">
                                  Legacy Report detected
                                </Badge>
                                <Button
                                  variant="ghost"
                                  disabled={isGenerating()}
                                  startIcon={<Icon icon="Report" />}
                                  class="w-full"
                                  onClick={generateReport}
                                >
                                  Replace hardware detection
                                </Button>
                              </Match>
                            </Switch>
                          </>
                        )}
                      </Match>
                    </Switch>
                  }
                />
              )}
            </Field>
          </Group>
        </div>
      </div>
      {props.footer}
    </Form>
  );
};
