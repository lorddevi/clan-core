## Summary 

Ready to manage your fleet of machines?

In this guide, we will create a declarative infrastructure using **clan**, **git**, and **nix flakes**.

You'll finish with a centrally managed fleet, ready to import your existing NixOS configuration.


## Requirements

Make sure you have the following:

* 💻 **Setup Device**: A Linux machine from which the setup commands will be run.

!!! Warning "Opertaing System Recommendations" 
    We are currently working on more refined operating system recommendations.

    - Minimum system requirements: 2 CPUs, 2GB RAM, 30gb HDD space, network interface

    - Root user access will be required throughout the whole setup.


* 🛠️ **Nix**: The Nix package manager installed on your setup device.

    ??? info "**How to install Nix**"

        **On Linux (or macOS):**

        1.  Run the recommended installer:
            ```shellSession
            curl --proto '=https' --tlsv1.2 -sSf -L [https://install.determinate.systems/nix](https://install.determinate.systems/nix) | sh -s -- install
            ```

        2.  After installation, ensure flakes are enabled by adding this line to `~/.config/nix/nix.conf`:
            ```
            experimental-features = nix-command flakes
            ```

        **On NixOS:**

        Nix is already installed. You only need to enable flakes for your user in your `configuration.nix`:

        ```nix
        {
          nix.settings.experimental-features = [ "nix-command" "flakes" ];
        }
        ```
        Then, run `nixos-rebuild switch` to apply the changes.

*  🛠️ **direnv**: Many commands in this guide will require direnv to be installed on your setup device.

    ??? info "**How to install direnv (nixOS)**"

        1.  Add the required lines to your `configuration.nix`:

            ```comfigueation.nix
            {
              programs.direnv.enable = true;
              programs.direnv.nix-direnv.enable = true;
            }
            ```
        2.  Run `sudo nixos-rebuild switch` and reboot.


        3.  Check the direnv version to see if the installation finisehd successfully:
            ```
            direnv --version
            ```

* 🎯 **Target Device(s)**: Any number of remote Linux or MacOS devices with SSH access to, or your local machine if NixOS.

* Estimated time for this step: 20 minutes


## Create a New Clan

A "Clan" is the top level concept of the environment you are building.

In your Clan, you will create and manage your machines, users, and services. It can later also define the relation between services and machines via roles.

1. Navigate to your desired directory:

    ```shellSession
    cd <your-directory>
    ```

2. Create a new clan flake:

    **Note:** This creates a new directory in your current location

    ```shellSession
    nix run "https://git.clan.lol/clan/clan-core/archive/main.tar.gz#clan-cli" --refresh -- flakes create
    ```

3. Enter a **name** in the prompt, for example my-new-clan:

    ```terminalSession
    Enter a name for the new clan: my-new-clan
    ```

## Project Structure

Your new directory, `my-new-clan`, should contain the following structure:

```
my-clan/
├── clan.nix
├── flake.lock
├── flake.nix
├── modules/
└── sops/
```

!!! note "Templates"
    This is the structure for the `default` template.

    Use `clan templates list` and `clan templates --help` for available templates & more. Keep in mind that the exact files may change as templates evolve.


## Activating the Environment

To get started, `cd` into your new project directory.

```shellSession
cd my-new-clan
```

Now, activate the environment using one of the following methods.

=== "Automatic (direnv, recommended)"

    First you need to install [direnv](https://github.com/direnv/direnv) to allow auto-loading `.envrc` bash files on `cd`  
    ```bash
    nix profile install nixpkgs#direnv
    ```

    Ontop of that you need the [nix-direnv](https://github.com/nix-community/nix-direnv) addon.
    ```bash
    nix profile install nixpkgs#nix-direnv
    ```

   - Direnv needs to [hook into your shell](https://direnv.net/docs/hook.html) to work.
     You can do this by executing following command. The example below will setup direnv for `zsh` and `bash`

    ```bash
    echo 'eval "$(direnv hook zsh)"' >> ~/.zshrc && echo 'eval "$(direnv hook bash)"' >> ~/.bashrc && eval "$SHELL"
    ```

    Run `direnv allow` to automatically load the environment whenever you enter this directory.
    ```shellSession
    direnv allow
    ```

=== "Manual (nix develop)"
    Run nix develop to load the environment for your current shell session.

    ```shellSession
    nix develop
    ```

## Checkpoint / Renaming Your Clan

Once your environment is active, verify that the clan command is available by running:

```shellSession
clan show
```

You should see the default metadata for your new clan:

```shellSession
Name: __CHANGE_ME__
Description: None
```

This confirms your setup is working correctly.

You can now change the default name and tld by editing the `meta.name` and `meta.tld` fields in your `clan.nix` file.

The meta.name will reflect the name of your clan. It is recommended to use the same name you entered during the creation process.

The metal.tld will function as your internal top level domain. Select something catchy, like clan.lol

```{.nix title="clan.nix" hl_lines="3 4"}
{
  # Ensure this is unique among all clans you want to use.
  meta.name = "__CHANGE_ME__";
  meta.tld = "changeme";

  # ...
  # elided
}
```

## Up Next

We will add machines to your freshly created clan during the next step.
