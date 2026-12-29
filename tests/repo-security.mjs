
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";

test("no provider credentials in tracked project files", () => {
  const files = execFileSync("git", ["ls-files", "-z"], {
    encoding: "utf8",
  }).split("\0").filter(Boolean);
  const sensitivePath = /(?:^|\/)(?:api\.txt|(?:\.env|[^/]+\.env)(?:\..*)?|private\/|secrets\/)|\.(?:pem|key|p12|pfx|jks)$/i;
  const providerToken = /(?:\bAQ\.[A-Za-z0-9_-]{30,}\b|\bAIza[A-Za-z0-9_-]{35}\b|\b(?:sk-(?:proj-|svcacct-|ant-)?|gsk_|gh[pousr]_)[A-Za-z0-9_-]{24,}\b)/;
  for (const file of files) {
    assert.ok(
      file === ".env.example" || !sensitivePath.test(file),
      "Sensitive file is tracked: " + file,
    );
    if (/\.(?:png|jpg|jpeg|webp|gif|ico|zip|woff2?|ttf)$/i.test(file)) continue;
    const contents = readFileSync(file, "utf8");
    assert.ok(!providerToken.test(contents), "Potential credential in: " + file);
  }
});
