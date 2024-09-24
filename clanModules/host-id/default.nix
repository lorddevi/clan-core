{
  config,
  pkgs,
  ...
}:

let
  var = config.clan.core.vars.generators.host-id.files.host-id.value or null;
in
{
  networking.hostId = var;

  clan.core.vars.generators.host-id = {
    files.host-id.secret = false;
    runtimeInputs = [
      pkgs.coreutils
      pkgs.bash
    ];
    script = ''
      head -c4 /dev/urandom \
        | od -A none -t x4 \
        | tr -d ' ' \
        | tr -d '\n' \
        > "$out/host-id"
    '';
  };
}
