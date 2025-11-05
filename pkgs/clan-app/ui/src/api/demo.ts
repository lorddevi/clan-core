import client from "@api/clan/client";

export async function resetDemoClan({
  clanUri,
}: {
  clanUri: string;
}): Promise<void> {
  await client.post("set_clan_demo", {
    body: {
      flake: {
        identifier: clanUri,
      },
    },
  });
}

export async function replayDemoSetup({
  clanUri,
}: {
  clanUri: string;
}): Promise<void> {
  //TOOD: Check if machine paul exists
  try {
    await client.post("create_machine", {
      body: {
        opts: {
          clan_dir: {
            identifier: clanUri,
          },
          machine: {
            name: "paul",
          },
        },
      },
    });
  } catch (e) {
    // ignore error
  }

  // TODO: Check if zerotier exists
  try {
    await client.post("set_service_instance", {
      body: {
        flake: {
          identifier: clanUri,
        },
        instance_ref: "zerotier",
        roles: {
          controller: {
            tags: {},
            settings: {},
            machines: {
              wendell: {},
            },
          },
          peer: {
            settings: {},
            machines: {},
            tags: { all: {} },
          },
        },
      },
    });
  } catch (e) {
    // ignore error
  }
}
