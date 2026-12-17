const fs = require('fs');
const path = require('path');

function patchFile(filePath, label) {
  if (!fs.existsSync(filePath)) {
    console.log(`[patch-sdk] File not found: ${filePath} (skipping ${label})`);
    return;
  }

  let content = fs.readFileSync(filePath, 'utf8');
  let modified = false;

  // Fix 1: Caller Boundary (Qu component for CustomMarkdown)
  // Ensure Qu passes children as the array of component descriptors that Card expects,
  // rather than a raw, non-array React Element.
  const quTarget = 'Qu=({customMarkdown:e})=>{const t=Je.TextContent;return a(Je.Card.component,{children:a(t.component,{variant:"clear",textMarkdown:e.content})})}';
  const quReplacement = 'Qu=({customMarkdown:e})=>{return a(Je.Card.component,{children:[{component:"TextContent",props:{variant:"clear",textMarkdown:e.content}}]})}';

  if (content.includes(quTarget)) {
    content = content.replace(quTarget, quReplacement);
    modified = true;
    console.log(`[patch-sdk] Applied Caller Boundary fix to Qu component in ${label}`);
  } else if (content.includes(quReplacement)) {
    console.log(`[patch-sdk] Qu component is already properly patched in ${label}`);
  } else {
    console.warn(`[patch-sdk] Qu target pattern not found in ${label}`);
  }

  // Fix 2: Component Boundary (Je.Card.component)
  // If children is already a rendered React element or null/undefined, handle safely
  // while preserving standard descriptor array mapping through K.
  const cardTarget = 'children:[t.map((l,c)=>a(K,{...l,overridesProps:Rd},c)),a(Dd,{})]';
  const cardReplacement = 'children:[Array.isArray(t)?t.map((l,c)=>a(K,{...l,overridesProps:Rd},c)):(t?t:null),a(Dd,{})]';

  if (content.includes(cardTarget)) {
    content = content.replace(cardTarget, cardReplacement);
    modified = true;
    console.log(`[patch-sdk] Applied Component Boundary fix to Card.component in ${label}`);
  } else if (content.includes(cardReplacement)) {
    console.log(`[patch-sdk] Card.component is already properly patched in ${label}`);
  } else {
    console.warn(`[patch-sdk] Card target pattern not found in ${label}`);
  }

  if (modified) {
    fs.writeFileSync(filePath, content, 'utf8');
    console.log(`[patch-sdk] Successfully wrote changes to ${label}`);
  }
  return modified;
}

// 1. Patch original SDK distribution file
const sdkIndexPath = path.join(__dirname, 'node_modules', '@thesysai', 'genui-sdk', 'dist', 'index.js');
const didPatch = patchFile(sdkIndexPath, '@thesysai/genui-sdk dist/index.js');

// 2. Clear Vite pre-bundled dependency cache only if SDK files were newly modified
if (didPatch) {
  const viteDir = path.join(__dirname, 'node_modules', '.vite');
  if (fs.existsSync(viteDir)) {
    fs.rmSync(viteDir, { recursive: true, force: true });
    console.log('[patch-sdk] Cleared Vite pre-bundled cache (.vite) to ensure patched SDK is loaded.');
  }
}
