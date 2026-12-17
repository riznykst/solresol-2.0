"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const i18n = require("../web/i18n.js");
const root = path.resolve(__dirname, "..");
const html = fs.readFileSync(path.join(root, "web", "index.html"), "utf8");
const app = fs.readFileSync(path.join(root, "web", "app.js"), "utf8");

const expectedLanguages = ["en", "ru", "de", "ja"];
const namespaces = [
  "meta", "brand", "hero", "language", "eyebrow", "sequence", "transport",
  "tempo", "chord", "pad", "upload", "commands", "unit", "footer", "noscript",
  "status", "toast", "rest", "remove", "error",
];
const base = i18n.translations.en;
const baseKeys = Object.keys(base.strings).sort();
const basePlurals = Object.keys(base.plurals).sort();
const baseDurations = Object.keys(base.durations).sort();
const baseChords = Object.keys(base.chords).sort();

function placeholders(text) {
  return [...String(text).matchAll(/\{(\w+)\}/g)]
    .map((match) => match[1])
    .sort();
}

assert.equal(i18n.defaultLanguage, "en", "English must be the default");
assert.deepEqual(i18n.languages, expectedLanguages, "unexpected language list");
assert.deepEqual(
  Object.keys(i18n.translations).sort(),
  [...expectedLanguages].sort(),
  "translation packs must match the supported languages",
);

for (const language of expectedLanguages) {
  const pack = i18n.translations[language];
  assert.ok(pack.locale, `${language}: missing number locale`);
  assert.deepEqual(
    Object.keys(pack.strings).sort(),
    baseKeys,
    `${language}: string keys differ from English`,
  );
  assert.deepEqual(
    Object.keys(pack.plurals).sort(),
    basePlurals,
    `${language}: plural keys differ from English`,
  );
  assert.deepEqual(
    Object.keys(pack.durations).sort(),
    baseDurations,
    `${language}: duration keys differ from English`,
  );
  assert.deepEqual(
    Object.keys(pack.chords).sort(),
    baseChords,
    `${language}: chord keys differ from English`,
  );

  for (const key of baseKeys) {
    const value = pack.strings[key];
    assert.equal(typeof value, "string", `${language}: ${key} is not a string`);
    assert.ok(value.trim().length > 0, `${language}: ${key} is empty`);
    assert.deepEqual(
      placeholders(value),
      placeholders(base.strings[key]),
      `${language}: placeholder mismatch in ${key}`,
    );
  }

  for (const key of basePlurals) {
    const forms = pack.plurals[key];
    assert.ok(Array.isArray(forms) && forms.length > 0, `${language}: ${key} is empty`);
    for (const form of forms) {
      assert.equal(typeof form, "string");
      assert.ok(form.trim().length > 0);
    }
  }
}

// Every static translation key used by the HTML must exist.
const htmlKeys = new Set();
for (const match of html.matchAll(/data-i18n(?:-aria-label|-title)?="([^"]+)"/g)) {
  htmlKeys.add(match[1]);
}
for (const key of htmlKeys) {
  assert.ok(key in base.strings, `HTML references an unknown key: ${key}`);
}

// Every dotted string literal that looks like a UI translation key must exist.
// This covers t(), setNowPlaying(), showToast(), showUploadStatus(), and
// warningKey assignments without maintaining a second manual key list.
const namespacePattern = new RegExp(
  `["']((?:${namespaces.join("|")})\\.[A-Za-z0-9_.]+)["']`,
  "g",
);
const appKeys = new Set();
for (const match of app.matchAll(namespacePattern)) {
  appKeys.add(match[1]);
}
for (const key of appKeys) {
  assert.ok(key in base.strings, `app.js references an unknown key: ${key}`);
}

// The language selector must expose every supported language.
for (const language of expectedLanguages) {
  assert.match(
    html,
    new RegExp(`<option value="${language}">`),
    `language picker is missing ${language}`,
  );
}
assert.match(html, /<html lang="en">/, "HTML must default to English");

console.log(
  `i18n OK: ${expectedLanguages.length} locales, ${baseKeys.length} strings, ` +
  `${htmlKeys.size} static keys, ${appKeys.size} dynamic keys`,
);
