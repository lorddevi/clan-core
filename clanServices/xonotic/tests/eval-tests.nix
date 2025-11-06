{
  module,
  clanLib,
  ...
}:
let
  testClan = clanLib.clan {
    self = { };
    # Point to the folder of the module
    directory = ./..;

    # Create some test machines
    machines.gameserver = {
      nixpkgs.hostPlatform = "x86_64-linux";
    };
    machines.client1 = {
      nixpkgs.hostPlatform = "x86_64-linux";
    };

    # Register the module for the test
    modules.xonotic = module;

    # Use the module in the test
    inventory.instances = {
      "xonotic" = {
        module.name = "xonotic";
        module.input = "self";

        roles.server.machines.gameserver = {
          settings = {
            hostname = "Test Xonotic Server";
            port = 26000;
            maxplayers = 32;
            sv_public = 1;
            sv_motd = "Welcome to the test server!";
            openFirewall = true;
          };
        };

        roles.client.machines.client1 = { };
      };
    };
  };
in
{
  /**
    We highly advocate the usage of:
    https://github.com/nix-community/nix-unit

    If you use flake-parts you can use the native integration: https://flake.parts/options/nix-unit.html
  */
  test_server_enabled = {
    # Allows inspection via the nix-repl
    # Ignored by nix-unit; it only looks at 'expr' and 'expected'
    inherit testClan;

    # Assert that the xonotic service is enabled on gameserver
    expr = testClan.config.nixosConfigurations.gameserver.config.services.xonotic.enable;
    expected = true;
  };

  test_server_port = {
    inherit testClan;
    # Assert that the port is correctly configured
    expr = testClan.config.nixosConfigurations.gameserver.config.services.xonotic.settings.port;
    expected = 26000;
  };

  test_server_hostname = {
    inherit testClan;
    # Assert that the hostname is correctly configured
    expr = testClan.config.nixosConfigurations.gameserver.config.services.xonotic.settings.hostname;
    expected = "Test Xonotic Server";
  };

  test_server_maxplayers = {
    inherit testClan;
    # Assert that maxplayers is correctly configured
    expr = testClan.config.nixosConfigurations.gameserver.config.services.xonotic.settings.maxplayers;
    expected = 32;
  };

  test_server_public = {
    inherit testClan;
    # Assert that sv_public is correctly configured
    expr = testClan.config.nixosConfigurations.gameserver.config.services.xonotic.settings.sv_public;
    expected = 1;
  };

  test_server_motd = {
    inherit testClan;
    # Assert that the MOTD is correctly configured
    expr = testClan.config.nixosConfigurations.gameserver.config.services.xonotic.settings.sv_motd;
    expected = "Welcome to the test server!";
  };

  test_server_net_address = {
    inherit testClan;
    # Assert that net_address defaults to "::" for IPv6 support
    expr = testClan.config.nixosConfigurations.gameserver.config.services.xonotic.settings.net_address;
    expected = "::";
  };

  test_firewall_tcp = {
    inherit testClan;
    # Assert that the firewall is open for TCP on the configured port
    expr = builtins.elem 26000 testClan.config.nixosConfigurations.gameserver.config.networking.firewall.allowedTCPPorts;
    expected = true;
  };

  test_firewall_udp = {
    inherit testClan;
    # Assert that the firewall is open for UDP on the configured port
    expr = builtins.elem 26000 testClan.config.nixosConfigurations.gameserver.config.networking.firewall.allowedUDPPorts;
    expected = true;
  };

  test_client_package = {
    inherit testClan;
    # Assert that the client machine has xonotic installed
    # Note: xonotic package has pname "xonotic-sdl"
    expr = builtins.any (
      pkg:
      let
        pname = pkg.pname or "";
      in
      pname == "xonotic" || pname == "xonotic-sdl"
    ) testClan.config.nixosConfigurations.client1.config.environment.systemPackages;
    expected = true;
  };
}
