(()=>{
"use strict";

const get = id => document.getElementById(id);
const form = get("builder");
const download = document.querySelector("button[type=submit]");

function preview() {
  const name = get("profile").value;
  const exe = get("exe").value.trim();
  const args = get("args").value.split("\n").map(line => line.trim()).filter(Boolean);
  const program = exe.split(/[\\/]/).pop().toLowerCase().replace(/\.exe$/, "");
  const shell = /^(cmd|pwsh|powershell|sh|bash|dash|zsh|fish|csh|ksh|wscript|cscript)$/;
  let error = "";
  if (!/^[A-Za-z0-9_-]{1,48}$/.test(name) || ["demo","local-map","local-find","local-check"].includes(name.toLowerCase()))
    error = "Use 1–48 letters (A–Z), digits, underscores or hyphens. Choose a name outside demo, local-map, local-find and local-check.";
  else if (!program || shell.test(program) || /[|<>"&{}]|\.(bat|cmd|ps1)$/i.test(exe))
    error = "Choose a trusted executable directly, without shell syntax or quotes.";
  else if (args.filter(arg => arg === "{task}").length !== 1 ||
           args.some(arg => arg !== "{task}" && arg.includes("{task}")))
    error = "Put {task} alone on exactly one line.";
  else if (args.some(arg => ["|", "||", "&&", ">", ">>", "<", ";"].includes(arg)))
    error = "Remove shell operators from the arguments.";

  get("error").textContent = error;
  get("result").textContent = error ? "" : JSON.stringify({[name]: [exe, ...args]}, null, 2);
  download.disabled = Boolean(error);
  return !error;
}

form.addEventListener("input", preview);
form.addEventListener("submit", event => {
  event.preventDefault();
  if (!preview()) return;
  const blob = new Blob([get("result").textContent + "\n"], {type: "application/json"});
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "profiles.local.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});
preview();
})();
