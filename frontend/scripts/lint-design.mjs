#!/usr/bin/env node
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const srcDir = path.resolve(__dirname, "../src");

let errorCount = 0;

// Patterns to forbid in frontend source files
const rules = [
  {
    name: "Oversized radius classes (use rounded-sm, rounded, rounded-md, or rounded-full)",
    regex: /\brounded-(lg|xl|2xl|3xl)\b/g,
  },
  {
    name: "Arbitrary radius brackets (use standard radius tokens)",
    regex: /\brounded-\[/g,
  },
  {
    name: "Heavy font weights (use font-normal, font-medium, or font-semibold)",
    regex: /\bfont-(black|extrabold)\b/g,
  },
  {
    name: "Heavy gradients (use flat surfaces with subtle borders)",
    regex: /\bbg-gradient-[a-z0-9-]+\b/g,
  },
  {
    name: "Backdrop blur (use solid or restrained semi-opaque black)",
    regex: /\bbackdrop-blur-[a-z0-9-]+\b|\bbackdrop-blur\b/g,
  },
  {
    name: "Heavy shadows (resting cards shadow-sm, hover and floating surfaces shadow-md)",
    regex: /\bshadow-(lg|xl|2xl|inner)\b/g,
  },
  {
    name: "Opacity hacks on tokens (use the -bg/-text/-border status tokens or a fill tone; only black/white overlays may use alpha)",
    regex: /\b(?:bg|border|ring|text|divide)-(?!black\/|white\/)[a-z0-9-]+\/\d+\b/g,
  },
  {
    name: "Translucent halos (focus rings are ring-2 ring-border-focus)",
    regex: /\bring-(2|4) ring-primary\b/g,
  },
  {
    name: "Arbitrary values (use the Tailwind scale or a semantic token)",
    regex: /\b(?:text|p[xytrbl]?|m[xytrbl]?|w|h|min-w|min-h|max-w|max-h|z|gap|top|left|right|bottom|leading|tracking)-\[/g,
  },
  {
    name: "transition-all outside width animations (use transition-colors or transition)",
    regex: /\btransition-all\b(?![^"'`]*\bh-full\b)(?<!\bh-full\b[^"'`]*)/g,
  },
  {
    name: "Page root on a fill tone (page roots use bg-background-page)",
    regex: /\bmin-h-(screen|dvh)\b[^"'`]*\bbg-background-(secondary|tertiary)\b/g,
  },
  {
    name: "Raw z-index numbers (use z-sticky, z-header, z-dropdown, z-modal or z-tooltip)",
    regex: /(?<![\w-])z-\d+\b/g,
  },
  {
    name: "Grey filled box (a padded, rounded fill tone inside a card; use plain text, dividers or a shared primitive)",
    regex: /["'`](?![^"'`]*\banimate-pulse\b)(?=[^"'`]*(?<![:\w-])rounded(?:-sm|-md)?(?![\w-]))(?=[^"'`]*(?<![:\w-])bg-background-(?:secondary|tertiary)\b)(?=[^"'`]*(?<![:\w-])p[xy]?-(?:[2-9]|1\.5|2\.5|3\.5)\b)[^"'`]*["'`]/g,
  },
  {
    name: "Raw emojis in UI code (use lucide-react icons)",
    regex: /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/gu,
  },
];

function scanDirectory(dir) {
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      scanDirectory(fullPath);
    } else if (/\.(tsx|ts|jsx|js|html)$/.test(entry.name)) {
      checkFile(fullPath);
    }
  }
}

function checkFile(filePath) {
  const content = fs.readFileSync(filePath, "utf-8");
  const lines = content.split("\n");
  const relPath = path.relative(path.resolve(__dirname, ".."), filePath);

  lines.forEach((line, idx) => {
    // Skip comment lines
    const trimmed = line.trim();
    if (trimmed.startsWith("//") || trimmed.startsWith("/*") || trimmed.startsWith("*")) {
      return;
    }

    for (const rule of rules) {
      // Keyboard hints, code samples and input-like controls may sit on a fill; others opt out explicitly.
      const allowFill =
        rule.name.startsWith("Grey filled box") &&
        (/<(kbd|code)\b/.test(line) || /lint-design-allow-fill/.test(line + (lines[idx - 1] ?? "")));
      if (!allowFill && rule.regex.test(line)) {
        console.error(`\x1b[31m[DESIGN VIOLATION]\x1b[0m ${relPath}:${idx + 1} - ${rule.name}`);
        console.error(`  > ${trimmed}`);
        errorCount++;
      }
      rule.regex.lastIndex = 0;
    }
  });
}

console.log(`Scanning frontend source directory: ${srcDir}...`);
scanDirectory(srcDir);

if (errorCount > 0) {
  console.error(`\n\x1b[31mFailed: ${errorCount} design standard violation(s) found.\x1b[0m`);
  process.exit(1);
} else {
  console.log(`\n\x1b[32mPassed: All frontend source files comply with the design system standard.\x1b[0m`);
  process.exit(0);
}
