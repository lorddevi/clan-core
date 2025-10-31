{
  name = "ssl";

  clan = {
    directory = ./.;
    inventory = {
      machines.peer1 = { };
      machines.peer2 = { };

      instances."test" = {
        module.name = "ssl";
        module.input = "self";
        roles.default.machines.peer1 = { };
      };
    };
  };

  testScript =
    { ... }:
    ''
      start_all()
    '';
}
