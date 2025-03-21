{
  config,
  pkgs,
  lib,
  ...
}:
let
  cfg = config.clan.dataMesher;
in

lib.throwIf true "i was included" {

  options.clan.dataMesher = {

    networkInterface = lib.mkOption {
      type = lib.types.str;
      description = ''
        The interface over which cluster communication should be performed.
        All the ip addresses associate with this interface will be part of
        our host claim, including both ipv4 and ipv6.
      '';
      example = "tailscale0";
    };

    bootstrapNodes = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      description = ''
        A list of bootstrap nodes that act as an initial gateway when joining
        the cluster.
      '';
      default = [ ];
      example = [
        "192.168.1.1:7946"
        "192.168.1.2:7946"
      ];
    };

    tld = lib.mkOption {
      type = lib.types.str;
      description = ''
        Top level domain for all host names claimed within the network.
      '';
      example = "sol";
      default = "clan";
    };

    # TODO, where do I get this?
    # public network key
    networkID = lib.mkOption {
      type = lib.types.str;
      description = ''
        Network ID. This is the public part of the network keypair
      '';
      example = "MCowBQYDK2VwAyEAQOoO3r3CwULLJbPumoQapoC8nHwMNYpvZj1Hftc6NJw=";
    };

    # flake = lib.mkOption {
    #   type = lib.types.str;
    #   description = "Flake reference";
    # };

  };

  imports = [
    "${
      (builtins.fetchTarball {
        url = "https://git.clan.lol/clan/data-mesher/archive/main.tar.gz";
        sha256 = "18k3pjssy4w8h63rilrsb8jkrhrm8jnb26k4f938claljk4wvgsa";
      })
    }/modules/nixos/data-mesher.nix"
  ];

  config = {

    # Generate host key.
    # TODO find out when/where to generate and distribute the network key.
    clan.core.vars.generators.data-mesher = {
      files.host_key = { };
      # files.network_key = { };
      runtimeInputs = [
        pkgs.coreutils
        pkgs.openssl
      ];
      script = ''
        openssl genpkey -algorithm ed25519 -out $out/host_key
        # openssl genpkey -algorithm ed25519 -out $out/network_key
      '';
    };

    services.data-mesher = {
      enable = true;
      openFirewall = true;

      settings = {
        host = {
          # A list of hostnames we want to claim.
          names = [ config.networking.hostName ];
          # Our host key.
          key_path = config.clan.core.vars.generators.data-mesher.files.host_key.path;
        };

        network.id = cfg.networkID;

        cluster = {
          interface = cfg.networkInterface;
          bootstrap_nodes = cfg.bootstrapNodes;
        };
      };

      # TODO do this from our deploying machine, eg. the laptop
      # Optional config to bootstrap a network's settings after the data-mesher instance has started.
      # The alternative is to manually bootstrap it by hand using the cli.
      # initNetwork = {
      #   enable = true;
      #
      #   # Path to the network's private key, which will be used to sign the settings.
      #   keyPath = config.clan.core.vars.generators.data-mesher.files.netwrok_key.path;
      #
      #   tld = cfg.tld;
      #
      #   # Host claim expiry.
      #   hostTTL = "168h"; # 7 days
      #
      #   # A list of host public keys (ed25519),
      #   # State signed by any of the listed host keys will be considered as authoritative for this network.
      #   # State not signed by one of these host keys will be discounted when merging.
      #   # In this example we are using the host key for this instance to also act as a signing key.
      #
      #   # TODO where do I get this?
      #   # -> all public host keys
      #   signingKeys = [ "MCowBQYDK2VwAyEAlADtqXxxM4dLRytVr2xeDEfOXHrWfb7ewB+0pqCJqGo=" ];
      # };
    };

  };
}
