const { execFileSync } = require("child_process");
const run = (src, input = "") =>
  execFileSync("pwsh.exe", ["-NoProfile", "-NonInteractive", "-Command", src], {
    encoding: "utf8",
    input,
    windowsHide: true,
  });
exports.safeStorage = (value) =>
  run(
    "$v=[Console]::In.ReadToEnd();ConvertTo-SecureString $v -AsPlainText -Force|ConvertFrom-SecureString|Set-Content .cache/check.dpapi",
    JSON.stringify(value),
  );
exports.read = () =>
  JSON.parse(
    run(
      '$v=Get-Content .cache/check.dpapi|ConvertTo-SecureString;[Console]::Write([Net.NetworkCredential]::new("",$v).Password)',
    ),
  );
