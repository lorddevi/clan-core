# Define and implement a third-party extensible vars backend interface for Clan

## Context

The goal of this ADR is to decouple Clan from Sops, this will allow us to delete all sops-related code from `clan_cli`, including the `secrets` clan subcommand. Clan was originally coupled with Sops and `sops-nix`, when the vars interface did not exist. Now that the vars interface is widely used by Clan, it makes sense to decouple Sops and `sops-nix` from Clan. Sops/`sops-nix` can be one of multiple (e.g. `pass`) ways, plugins, to choose from to store secrets.

Next, we explain how `vars` works, and how it is implemented in Clan, finally we propose incremental changes to that implementation to improve separation of concerns.

Vars is a NixOS interface that allows NixOS module authors to declare, secrets or credentials, for NixOS services, and then generate those secrets, prompting the user for any required input, ahead of deploying a NixOS system. The vars interface streamlines, and unifies, how secrets can be managed in NixOS. Vars is inspired by existing project like `sops-nix` or `agenix[-rekey]`, and builds upon them.

While vars appears as a fully Nix-defined interface, it cannot be fully implemented in Nix, and when a NixOS system using vars is deployed, Nix and non-Nix moving parts interact with each other:

1. The `vars` for a NixOS module/service are declared (in a NixOS module);
1. The `vars` system itself is configured along (in) your NixOS configuration;
1. Ahead of the deployment of a NixOS machine its `vars` declarations are (topologically) sorted according to their inter-dependencies;
1. This yields a graph of vars *generators*, and for each of them:
   1. The user is prompted for values;
   1. The user input is used to generate the actual secrets, with each secret as a file that can be used in NixOS (configuration);
   1. Each secret is stored in a *vars backend* (e.g. `sops`, `pass`, etc.) through some CRUD interface;
1. When the NixOS machine is deployed the *vars backend* can upload data to the host;
1. The *vars backend* also provides NixOS configuration that sets the final path on the system for secrets (the paths applications will read), and makes use of the data uploaded in the previous step, for a `sops` backend this NixOS configuration referred here is simply `sops-nix`.
1. At this point everything is in place to activate the new system: secrets have been generated, stored or retrieved from some "vault", uploaded to the system, and the system is configured to use them.

Clan implements it in its Python CLI by:

1. Exporting all the `vars` declaration for a NixOS machine;
1. Prompt the user for input over stdin;
1. Call each var generator's script, this generates the secret files we have to store;
1. A CRUD interface (`StoreBase`), used to implement secret storage, and upload (*vars backend*);
1. A NixOS module for each *vars backend* implementation.

The two main vars backend in Clan are `sops-nix` and `pass`.

## Decision

TBD:

- Explain new ADR-7 vars settings interface;
- Explain new ADR-7 StoreBase interface;
- Explain new ADR-7 related python packages in clan-core;
- Detail migration and deprecation paths.

## Consequences

TBD:

- addressing tech debt;
- modularization within the monorepo
- gives us an extension point;
- Hopefully helps other implement vars in other projects than clan, the upstream Nix PR can progress based on how vars can be used and implemented;

## History

By ascending date.

The original title for this ADR was:

*« Decoupling the sops vars implementation from `clan-cli` »*.

*And thinking about what non-clan specific vars backends could look like.*

### As of 2025-04-02

I[^me], have been thinking about how we could decouple the sops vars implementation from `clan-cli`, and the goal of this longer form post, is to help me / us converge towards some kind of spec of what that means. A few things are spinning in my head, points are numbered for easy referencing:

1. The sops-nix backend stores the secrets in the same repository as the clan which is problematic because it leaks metadata, e.g. the name of all the users in your directory as soon as you need to create per-users secrets;
   1. I understand the [pass]\([-age]) backends are not subject to this issue, but otoh you can't specify recipients on a per-secret basis, the entire store is encrypted with the same set of PGP or AGE keys;
   1. Having different, human or admins, recipients for different secrets is not something I did so far, but being able to delegate some of the administration of a clan (and therefore its secrets) seems interesting;
   1. Having a different repository (flake) for the secrets with the sops-nix backend adds complexity because now the flake for the clan has to manage the flake with the secrets as a dependency (see also 3.2.4);
1. Legacy secrets management in `clan-cli` is a tech-debt issue, and I feel like it should be kept separate from the work discussed here, in other words:
   1. focus on vars backend, i.e. modify `clan_cli.vars.secret_modules.sops.SecretStore` so that it doesn't call into `clan_cli.secrets` anymore;
   1. finish the vars migration;
   1. define which feature currently under `clan secrets` is needed in this spec (clan user/admin management are top of mind);
   1. finally cutoff the old code once it has been replaced by something new;
1. Looking forward to the long-term, I keep thinking about [Nixpkgs#370444], and how whatever spec we come-up with could be used upstream.
   1. The PR integrates vars in the NixOS module system, then a *call* to a vars backend can be implemented as a NixOS module system.
      1. Emphasis on *call*, because prompting for vars values cannot be done during module evaluation. The [current idea] is to generate a call to a vars backend when building a NixOS configuration, and execute the call before the new configuration is activated.
   1. With Clan, the execution of calls to vars backends happens separately from building a NixOS configuration:
      1. The NixOS configuration [specifies] which vars backend to use;
      1. The vars definitions are [exported] to [JSON];
      1. The JSON is [loaded by the clan cli] and used to [execute] the call to the vars backend;
      1. The result is [uploaded] to the NixOS host prior to evaluating and activating the host config;
         1. *uploaded* can be a little confusing, for example the sops-nix backend places the secrets in the Nix store, what really gets uploaded is the [private key] the host will use to decrypt the secrets (from the store).
   1. Thinking about this points, means that we are working on two different specs:
      1. How vars backends will look like in NixOS (and not just clan);
      1. The spec for a sops-nix vars backend (separate repo or not, cli interface to manage users…).
1. We could also totally ignore upstream for now;
1. Secret rotation, I have not put too much thought in that yet, dependencies worry me, e.g. :
   1. The secrets for a service are rotated which invalidates secrets that were generated by this service, and fed back into the system (not something I ran into so far).
      1. It makes me think that generators may wish to access APIs, see next point.
1. Should we think about supporting more than one vars backend per NixOS configuration? I find this gets interesting in multi-tenancy scenarios like containers, when different secrets for a system may be owned by different organizations. e.g imagine some deployment pipeline pausing until all secrets have been provided through a secrets backend that can be polled over an API.

[pass]: http://passwordstore.org/
[-age]: https://github.com/FiloSottile/passage
[Nixpkgs#370444]: https://github.com/NixOS/nixpkgs/pull/370444
[current idea]: https://github.com/NixOS/nixpkgs/pull/370444#issuecomment-2579942244
[specifies]: https://github.com/clan-lol/clan-core/blob/6ccdfe278d8aa2f14b849e0a1298c4f810438517/nixosModules/clanCore/vars/settings-opts.nix#L3
[exported]: https://github.com/clan-lol/clan-core/blob/6ccdfe278d8aa2f14b849e0a1298c4f810438517/nixosModules/clanCore/vars/default.nix#L38
[JSON]: https://github.com/clan-lol/clan-core/blob/6ccdfe278d8aa2f14b849e0a1298c4f810438517/nixosModules/clanCore/outputs.nix#L87
[loaded by the clan cli]: https://github.com/clan-lol/clan-core/blob/6ccdfe278d8aa2f14b849e0a1298c4f810438517/pkgs/clan-cli/clan_cli/machines/machines.py#L139
[execute]: https://github.com/clan-lol/clan-core/blob/6ccdfe278d8aa2f14b849e0a1298c4f810438517/pkgs/clan-cli/clan_cli/vars/generate.py#L228
[uploaded]: https://github.com/clan-lol/clan-core/blob/6ccdfe278d8aa2f14b849e0a1298c4f810438517/pkgs/clan-cli/clan_cli/machines/update.py#L133
[private key]: https://github.com/clan-lol/clan-core/blob/6ccdfe278d8aa2f14b849e0a1298c4f810438517/pkgs/clan-cli/clan_cli/vars/secret_modules/sops.py#L191

### As of 2025-04-08

This document was circulated, and some conversation happened with NixOps4 about `vars` in `#deployments:nixos.org`. I feel like, as a community, we are still in a "discovery phase" regarding `vars`, therefore I believe:

- It makes sense to focus on clan in this spec;
- We can think of this spec as an other iteration, or demonstration, of `vars`.

I wish this iteration can help continue the upstream conversation on `vars`.

### As of 2025-04-18

- Started working on incremental changes over the existing Nix, and Python vars interfaces, and they made sense to @lassulus;
- Committed WIP;
- Rewrote ADR context section.

[^me]: @kalessin:cybre.space
