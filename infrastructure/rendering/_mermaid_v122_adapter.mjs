// Packaged SDK adapter for the admitted Mermaid CLI 12.2.0 public run API.
// Manuscripts supply diagram text only; no manuscript JavaScript is imported.
import fs from "node:fs";
import { createRequire } from "node:module";
import { sourceDefaultBrowser, sourceDefaultMermaidConfig, embedUsedSourceDefaultFaces } from "./_mermaid_source_font_default.mjs";
import path from "node:path";
import { createHash, randomUUID } from "node:crypto";
import { pathToFileURL } from "node:url";

function literalFile(filename, limit) {
  if (typeof filename !== "string" || !path.isAbsolute(filename)) {
    throw new Error("Mermaid adapter requires explicit absolute file inputs");
  }
  const info = fs.lstatSync(filename);
  if (!info.isFile() || info.isSymbolicLink() || info.size > limit) {
    throw new Error("Mermaid adapter input is not a bounded regular file");
  }
  return fs.readFileSync(filename, "utf8");
}

const retainProduction = [4, 5].includes(process.argv.length) &&
  /^--native-production-png=(pdf|portable|web|standalone)$/.test(process.argv[3]);
// A Source reference or a supervised PNG may bind an actual Chrome bundle.
// The consumer and the executable observation remain separate arguments.
const application = process.argv.length === (retainProduction ? 5 : 4) &&
  /^--source-chrome-application=([a-f0-9]{64})$/.exec(process.argv.at(-1))?.[1];
if (process.argv.length !== 3 && !application && !(retainProduction && process.argv.length === 4)) {
  throw new Error("Mermaid adapter accepts exactly one literal JSON request file");
}
const requestBody = literalFile(process.argv[2], 1024 * 1024);
const request = JSON.parse(requestBody);
const keys = ["font_profile", "font_profile_sha256", "input", "output", "output_format", "package_root", "puppeteer_config", "render_profile", "schema_version"];
if (request === null || Array.isArray(request) ||
    JSON.stringify(Object.keys(request).sort()) !== JSON.stringify(keys) ||
    !["template-mermaid-v122-source-pinned-default-theme-viewport-licensed-font-request-v1", "template-mermaid-v122-standalone-viewport-licensed-font-request-v1"].includes(request.schema_version) ||
    !["svg", "png"].includes(request.output_format)) {
  throw new Error("Mermaid adapter request differs from its finite admitted schema");
}
// Exact CLI12.2 public API; the SDK retains its own licensed font constructor
// before layout and used-face embedding. New upstream defaults remain disabled.
if (!/^24\.[0-9]+\.[0-9]+$/.test(process.versions.node)) {
  throw new Error("Source-pinned Mermaid12.2 requires its genuinely selected Node24 profile");
}
const expectedProfile = {
  theme: "default", font_embed: false, background_color: "white",
  source_default_font: "template-source-mermaid-licensed-default-font-v1", source_used_face_embedding: true,
  viewport_width: 1400, viewport_height: 900, device_scale_factor: 1, hand_drawn_seed: 1,
};
const profile = request.render_profile;
const standalone = request.schema_version === "template-mermaid-v122-standalone-viewport-licensed-font-request-v1";
if (application && standalone) throw Error("Source browser observation requires the fixed rendering profile");
if (retainProduction && (request.output_format !== "png" || standalone)) {
  throw Error("Native production requires the fixed Source PNG profile");
}
if (standalone) {
  if (profile === null || typeof profile !== "object" || Array.isArray(profile) ||
      !Number.isSafeInteger(profile.viewport_width) || profile.viewport_width <= 0 ||
      !Number.isSafeInteger(profile.viewport_height) || profile.viewport_height <= 0 ||
      typeof profile.background_color !== "string" || !profile.background_color ||
      profile.background_color.length > 4096) {
    throw Error("standalone Mermaid viewport/background require literal caller values");
  }
  expectedProfile.viewport_width = profile.viewport_width;
  expectedProfile.viewport_height = profile.viewport_height;
  expectedProfile.background_color = profile.background_color;
}
if (profile === null || Array.isArray(profile) || typeof profile !== "object" ||
    JSON.stringify(Object.keys(profile).sort()) !== JSON.stringify(Object.keys(expectedProfile).sort()) ||
    Object.entries(expectedProfile).some(([key, value]) =>
      typeof profile[key] !== typeof value || profile[key] !== value)) {
  throw new Error("Mermaid adapter rendering profile changes the source-owned default theme");
}
for (const name of ["package_root", "input", "output"]) {
  if (typeof request[name] !== "string" || !path.isAbsolute(request[name]) ||
      request[name].length > 4096) {
    throw new Error("Mermaid adapter paths require explicit bounded literals");
  }
}
if (!request.input.endsWith(".mmd") || !request.output.endsWith("." + request.output_format)) {
  throw new Error("Mermaid adapter requires original diagram data and its declared native output format");
}
const sourceBody = literalFile(request.input, 1024 * 1024);
const packageInfo = JSON.parse(literalFile(path.join(request.package_root, "package.json"), 1024 * 1024));
if (packageInfo.name !== "@mermaid-js/mermaid-cli" || packageInfo.version !== "12.2.0" ||
    packageInfo.exports?.["."]?.default !== "./src/index.js") {
  throw new Error("Mermaid adapter has no admitted API profile for this selected package");
}
const config = request.puppeteer_config === null ? {} :
  JSON.parse(literalFile(request.puppeteer_config, 1024 * 1024));
if (config === null || Array.isArray(config) || typeof config !== "object") {
  throw new Error("Mermaid adapter Puppeteer configuration must be literal JSON data");
}
const apiPath = path.join(request.package_root, "src/index.js");
literalFile(apiPath, 1024 * 1024);
// Genuine live diagnostic API observations are retained in the supervised raw
// stdout. They report loaded names, not a body-hash/kernel/cache admission.
// Keep environment variables, host credentials and network metadata private.
if (typeof process.report?.getReport !== "function" ||
    typeof process.report.excludeNetwork !== "boolean") {
  throw new Error("Source122 Node profile lacks its actual bounded live diagnostic API");
}
process.report.excludeNetwork = true;
function libraryIdentity(info) {
  return Object.fromEntries(["dev", "ino", "nlink", "mode", "size", "mtimeNs", "ctimeNs"].map(
    name => [name, String(info[name])],
  ));
}
function isLinuxKernelVirtualProvider(filename) {
  return process.platform === "linux" && filename === "linux-vdso.so.1";
}
function observeLiveLibraryBody(filename) {
  // The actual Node API names the kernel mapping; it supplies no file body.
  if (isLinuxKernelVirtualProvider(filename)) {
    return { path: filename, status: "unsupported-kernel-virtual-provider",
      reason: "linux-kernel-vdso-has-no-regular-file-body; separate-kernel-closure-required" };
  }
  let descriptor;
  try {
    descriptor = fs.openSync(filename, "r");
    const before = fs.fstatSync(descriptor, { bigint: true });
    if (!before.isFile() || before.size > 536870912n) {
      throw new Error("loaded-library-file-kind-or-byte-bound");
    }
    const hash = createHash("sha256");
    const buffer = Buffer.alloc(1048576);
    let consumed = 0;
    for (;;) {
      const count = fs.readSync(descriptor, buffer, 0, buffer.length, null);
      if (count === 0) break;
      consumed += count;
      if (BigInt(consumed) > before.size) throw new Error("loaded-library-grew");
      hash.update(buffer.subarray(0, count));
    }
    const after = fs.fstatSync(descriptor, { bigint: true });
    const resolvedAfter = fs.statSync(filename, { bigint: true });
    const beforeIdentity = libraryIdentity(before);
    const afterIdentity = libraryIdentity(after);
    if (BigInt(consumed) !== before.size ||
        JSON.stringify(beforeIdentity) !== JSON.stringify(afterIdentity) ||
        JSON.stringify(afterIdentity) !== JSON.stringify(libraryIdentity(resolvedAfter))) {
      throw new Error("actual-loaded-library-body-or-physical-identity-changed");
    }
    return { path: filename, status: "observed-regular-body", bytes: consumed,
      sha256: hash.digest("hex"), identity_before: beforeIdentity, identity_after: afterIdentity };
  } catch (error) {
    return { path: filename, status: "unsupported-loaded-provider", reason:
      typeof error.code === "string" ? error.code : "actual-loaded-library-file-or-byte-custody-refused" };
  } finally {
    if (descriptor !== undefined) fs.closeSync(descriptor);
  }
}
// Read the actual procfs snapshots only while the supervised process owns
// these children. An unavailable observation remains explicit, including on
// a host where Chrome does not permit access to the renderer's mappings.
function processMaps(pid) {
  if (process.platform !== "linux" || !Number.isSafeInteger(pid) || pid <= 1)
    throw Error("unsupported-host-or-process");
  const fd = fs.openSync("/proc/" + pid + "/maps", "r");
  try {
    const buffer = Buffer.alloc(8 * 1024 * 1024 + 1);
    let size = 0;
    for (;;) {
      const count = fs.readSync(fd, buffer, size, buffer.length - size, null);
      if (!count) break;
      size += count;
      if (size === buffer.length) throw Error("process-map-budget");
    }
    return buffer.toString("utf8", 0, size).trimEnd().split("\n").map(line => line.trim().split(/\s+/));
  } finally { fs.closeSync(fd); }
}
function kernelMapping(libraries) {
  try {
    const mappings = processMaps(process.pid);
    const found = mappings.filter(row => row[5] === "[vdso]");
    if (found.length !== 1 || found[0].length !== 6) return {unavailable: "kernel-mapping-roster"};
    if (retainProduction) {
      // Resolve the executable mappings to their actual files. The diagnostic
      // API can report loader aliases such as /lib64, so compare device/inode.
      const node = fs.statSync(process.execPath, {bigint: true});
      const expected = new Set([node.dev + ":" + node.ino]);
      for (const library of libraries) {
        if (isLinuxKernelVirtualProvider(library.path)) continue;
        const file = library.identity_before;
        if (!file) return {unavailable: "node-library-body"};
        expected.add(file.dev + ":" + file.ino);
      }
      const actual = new Set();
      for (const [, mode, , device, inode, name] of mappings) {
        if (mode.includes("x") && name?.startsWith("/"))
          actual.add(deviceNumber(device) + ":" + inode);
      }
      if (actual.size !== expected.size || [...expected].some(key => !actual.has(key)))
        return {unavailable: "node-executable-file-mappings"};
    }
    const [range, permissions, , device, inode, label] = found[0];
    // An opaque mapping identity is not a disk path, file body or loader close.
    return {label, permissions, device, inode, range_sha256: createHash("sha256").update(range).digest("hex")};
  } catch { return {unavailable: "kernel-mapping-observation"}; }
}
function deviceNumber(device) {
  const [major, minor] = device.split(":").map(value => BigInt("0x" + value));
  return ((major & 0xfffn) << 8n) | (minor & 0xffn) | ((major >> 12n) << 44n) | ((minor >> 8n) << 20n);
}
async function observePaintImages(browser) {
  let client;
  try {
    const child = browser.process();
    const executable = config.executablePath;
    if (!child?.pid || child.spawnfile !== executable || fs.realpathSync.native(executable) !== executable)
      throw Error("browser-executable");
    client = await browser.target().createCDPSession();
    const {processInfo} = await client.send("SystemInfo.getProcessInfo");
    const owners = processInfo.filter(row => row.type === "browser");
    if (processInfo.length > 128 || owners.length !== 1 || owners[0].id !== child.pid)
      throw Error("browser-cdp-roster");
    const roles = new Map(), observed = new Map();
    let total = 0;
    for (const {type, id} of processInfo) {
      if (!["browser", "renderer", "GPU"].includes(type)) continue;
      const mappings = processMaps(id);
      if (fs.realpathSync.native("/proc/" + id + "/exe") !== executable)
        throw Error("browser-process-executable");
      const paths = new Set();
      for (const [, permissions, , device, inode, name, ...extra] of mappings) {
        if (!permissions.includes("x") || !name?.startsWith("/")) continue;
        if (extra.length || ![path.dirname(executable), "/usr/lib", "/usr/lib64"].some(
          root => name.startsWith(root + "/")) || fs.realpathSync.native(name) !== name)
          throw Error("unadmitted-browser-image");
        if (!observed.has(name)) {
          const body = observeLiveLibraryBody(name);
          if (body.status !== "observed-regular-body" || !body.bytes ||
              (total += body.bytes) > 2147483648 || observed.size >= 1024)
            throw Error("unavailable-browser-image");
          observed.set(name, body);
        }
        const held = observed.get(name).identity_before;
        if (held.ino !== inode || BigInt(held.dev) !== deviceNumber(device))
          throw Error("mapped-file-identity");
        paths.add(name);
      }
      if (!paths.has(executable)) throw Error("missing-browser-image");
      if (!roles.has(type)) roles.set(type, new Set());
      for (const name of paths) roles.get(type).add(name);
    }
    if (!roles.has("browser") || !roles.has("renderer")) throw Error("missing-paint-process");
    return {
      schema_version: "template-linux-browser-images-v1", application, executable,
      modules: Object.fromEntries(Array.from(observed, ([name, {sha256, bytes}]) => [name, {sha256, bytes}])),
      roles: Object.fromEntries(Array.from(roles, ([type, paths]) => [type, [...paths].sort()])),
    };
  } catch (error) {
    const reason = error.code || (/^[a-z-]+$/.test(error.message) ? error.message : "cdp-process-observation");
    return {unavailable: String(reason)};
  } finally { if (client) await client.detach(); }
}
const paintImages = {};
let browserClose;
function retainLiveLoadedReport(phase) {
  const report = process.report.getReport();
  if (report?.header?.processId !== process.pid ||
      report.header.nodejsVersion !== process.version ||
      !Array.isArray(report.sharedObjects) || report.sharedObjects.length > 4096 ||
      report.sharedObjects.some(name => typeof name !== "string" ||
        (!path.isAbsolute(name) && !isLinuxKernelVirtualProvider(name)) ||
        name.length > 4096 || name.includes("\0"))) {
    throw new Error("Actual Node diagnostic API lacks its finite original loaded-library observation");
  }
  const loadedLibraryBodies = report.sharedObjects.map(observeLiveLibraryBody);
  const observedBytes = loadedLibraryBodies.reduce((total, row) => total + (row.bytes ?? 0), 0);
  if (observedBytes > 1073741824) {
    throw new Error("Source122 actual live loaded-library body closure exceeds its existing finite byte bound");
  }
  const encoded = JSON.stringify({
    schema_version: "template-native-source122-node-live-loaded-report-v1",
    api: "process.report.getReport", phase, pid: process.pid, owner_pid: process.ppid,
    node_version: process.version, platform: process.platform, architecture: process.arch,
    shared_objects: report.sharedObjects, loaded_library_bodies: loadedLibraryBodies,
    ...(application ? {kernel_mapping: kernelMapping(loadedLibraryBodies),
      ...(phase === "after-run" ? {browser_images: paintImages,
        ...(retainProduction ? {browser_close: browserClose} : {})} : {})} : {}),
    remaining_admission: ["source-required loaded library bodies and shared-cache/kernel closure"],
  }) + "\n";
  if (Buffer.byteLength(encoded, "utf8") > 2 * 1024 * 1024) {
    throw new Error("Source122 actual live loaded-library record exceeds original raw-stream capacity");
  }
  process.stdout.write(encoded);
}
retainLiveLoadedReport("before-import");
const fontBody = Buffer.from(literalFile(request.font_profile, 67108864));
if (createHash("sha256").update(fontBody).digest("hex") !== request.font_profile_sha256)
  throw Error("Source font profile input differs");
const fontProfile = JSON.parse(fontBody);
const require = createRequire(apiPath);
const [{renderMermaid}, {default: puppeteer}] = await Promise.all([
  import(pathToFileURL(apiPath).href), import(pathToFileURL(require.resolve("puppeteer")).href),
]);
const observations = [];
const browser = await puppeteer.launch({headless: "shell", ...config});
const closed = retainProduction && application ? new Promise((resolve, reject) => {
  const child = browser.process();
  if (!child?.pid) return reject(Error("Missing Puppeteer child process"));
  // Node emits close after the supervised child has exited and its stdio closed.
  child.once("close", (code, signal) => resolve({pid: child.pid, code, signal}));
}) : undefined;
try {
  const observePaint = application ? async phase => {
    const pid = browser.process()?.pid;
    if (!pid || (paintImages.pid && paintImages.pid !== pid) || paintImages[phase])
      throw Error("Source browser child or observation order changed");
    paintImages.pid = pid;
    paintImages[phase] = await observePaintImages(browser);
  } : undefined;
  const rendered = await renderMermaid(sourceDefaultBrowser(browser, fontProfile, observations, observePaint),
    sourceBody, request.output_format, {
      mermaidConfig: { ...sourceDefaultMermaidConfig(), handDrawnSeed: profile.hand_drawn_seed },
      backgroundColor: profile.background_color, fontEmbed: false,
      viewport: {width: profile.viewport_width, height: profile.viewport_height, deviceScaleFactor: 1},
    });
  if (observations.length !== 1) throw Error("Source before-layout font invocation differs");
  const output = request.output_format === "svg" ?
    embedUsedSourceDefaultFaces(rendered.data, fontProfile, observations[0]) : Buffer.from(rendered.data);
  if (retainProduction) {
    // The live ToolAPI retains this child's raw stdout. Bind the bytes returned
    // by renderMermaid to a fresh, exclusively created file before publication.
    const chrome = browser.process();
    if (!chrome?.pid || !path.isAbsolute(chrome.spawnfile) || output.length > 2 * 1024 * 1024)
      throw Error("Missing browser child or unbounded native PNG");
    const temporary = request.output + "." + randomUUID() + ".tmp";
    const descriptor = fs.openSync(temporary, "wx+");
    let published = false;
    try {
      fs.writeFileSync(descriptor, output);
      const written = Buffer.alloc(output.length);
      if (fs.readSync(descriptor, written, 0, written.length, 0) !== output.length || !written.equals(output))
        throw Error("Native Mermaid output differs from actual generated PNG");
      fs.renameSync(temporary, request.output);
      published = true;
      const held = fs.fstatSync(descriptor, {bigint: true});
      const visible = fs.lstatSync(request.output, {bigint: true});
      if (!visible.isFile() || held.dev !== visible.dev || held.ino !== visible.ino ||
          held.nlink !== 1n || held.size !== BigInt(written.length))
        throw Error("Native Mermaid output lost its actual file identity");
      const proof = JSON.stringify({
        schema_version: "template-mermaid-production-png-v1", pid: process.pid, owner_pid: process.ppid,
        browser_pid: chrome.pid, browser: chrome.spawnfile, output: request.output, consumer: process.argv[3].split("=")[1],
        request_sha256: createHash("sha256").update(requestBody).digest("hex"),
        source_sha256: createHash("sha256").update(sourceBody).digest("hex"),
        png: written.toString("base64"), fonts: observations[0],
      }) + "\n";
      if (Buffer.byteLength(proof, "utf8") > 4 * 1024 * 1024)
        throw Error("Native production exceeds the remaining bounded stdout");
      process.stdout.write(proof);
    } finally {
      fs.closeSync(descriptor);
      if (!published) fs.unlinkSync(temporary);
    }
  } else {
    fs.writeFileSync(request.output, output);
  }
  fs.writeFileSync(request.output + ".source-fonts.json", JSON.stringify(observations[0]) + "\n");
} finally { await browser.close(); }

if (closed) browserClose = await closed;
retainLiveLoadedReport("after-run");
