{ pkgs }:
{
  mkResticGenerator = machineName: rec {

    files."restic-rest-pass" = { };
    files."restic-rest-env" = { };
    files."restic-repokey" = { };

    share = true;

    validation.name = script;

    runtimeInputs = [ pkgs.xkcdpass ];

    script = ''
      xkcdpass -n 4 -d - > "$out/restic-rest-pass"
      xkcdpass -n 4 -d - > "$out/restic-repokey"
      echo "RESTIC_REST_USERNAME=${machineName}" > $out/restic-rest-env
      echo "RESTIC_REST_PASSWORD=$(cat $out/restic-rest-pass)" >> $out/restic-rest-env
    '';
  };
}
