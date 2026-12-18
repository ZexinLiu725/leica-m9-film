// Export the GR II Positive definition through the public GRKit v1.7.3 site API.
// Usage: node gr2_export_reference.mjs <extracted GRKit site directory> <Ricoh ZIP> [preview RGB]
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

async function main() {
  const [site, firmware, preview] = process.argv.slice(2);
  if (!site || !firmware || process.argv.length > 5) {
    throw new Error('Provide the extracted GRKit v1.7.3 site, Ricoh GR II 3.00 ZIP, and optional preview path');
  }

  const assets = resolve(site, 'assets');
  const wasm = await import(pathToFileURL(resolve(assets, 'grkit_wasm-CUPiPKlE.js')).href);
  await wasm.default({ module_or_path: readFileSync(resolve(assets, 'grkit_wasm_bg-BEnq4tIT.wasm')) });

  const catalog = JSON.parse(readFileSync(resolve(site, 'effects/gr3-2.10/catalog.json'), 'utf8'));
  if (!Array.isArray(catalog.base_gamma) || catalog.base_gamma.length !== 256) {
    throw new Error('GRKit GR III 2.10 catalog is missing its 256-value base gamma table');
  }
  const baseGamma = Uint16Array.from(catalog.base_gamma);
  const looks = wasm.nativeLooks(readFileSync(firmware), baseGamma);
  try {
    const effect = looks.find((look) => look.id === 'gr2-positive-film' && look.version === '3.00');
    if (!effect) throw new Error('GRKit did not identify GR II Positive from firmware 3.00');
    if (preview) writeFileSync(preview, effect.preview);
    process.stdout.write(`${effect.definition.trimEnd()}\n`);
  } finally {
    for (const look of looks) look.free();
  }
}

try {
  await main();
} catch (error) {
  process.stderr.write(`${error.message}\n`);
  process.exitCode = 1;
}
