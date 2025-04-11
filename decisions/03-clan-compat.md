# ADR: Always Call the Correct Clan Version from Flake Input

## Status
Open

## Context
We are encountering random breakages in the clan-cli tool. The root cause is that the Nix code inside a clan can be outdated compared to what clan-cli expects. This mismatch results in missing attributes or other incompatibilities at runtime.

The challenge is to ensure that the command-line tool always uses a compatible version of clan-cli. Two potential strategies were identified:

1. Maintain backwards compatibility by adding tests:
   - Develop tests that explicitly cover older versions of the clan code.
   - Downside: This approach requires duplicating old versions of the clan code which increases complexity and maintenance overhead.
   - Downside: We need to maintain legacy code in clan-cli

2. Dynamically resolve the clan-cli version from the flake inputs:
   - Modify the clan command (using the `exec` functionality) to look into the flake inputs of the clan.
   - This allows the tool to select and call the correct version of clan-cli that corresponds to the current Nix code.
   - Upside: Eliminates the need for redundant tests and version duplication.
   - Downside: Needs to build clan-cli once for every clan directory

## Decision
We will proceed with Option 2: modifying the clan command to utilize the version information provided in the flake inputs. This dynamic approach improves consistency, reduces maintenance burdens, and ensures that the correct clan-cli package is executed.

