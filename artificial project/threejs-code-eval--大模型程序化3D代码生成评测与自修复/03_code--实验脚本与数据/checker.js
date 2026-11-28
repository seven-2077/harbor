/**
 * checker.js —— 对提取出的 Three.js 脚本做词法统计（不依赖浏览器/GPU）。
 * 用法：node checker.js <path/to/scene.mjs>
 * 输出：单行 JSON 到 stdout。
 *
 * 说明：
 *  - 基于「去注释 / 去字符串后的词法扫描 + 花括号配对的循环体识别」，不是完整 AST 分析。
 *  - Mesh 数量采用「循环感知估算」：循环体内部的几何/Mesh 构造 × 循环迭代次数 + 循环体外构造。
 *    迭代次数从 `for(i=A;i<B;i++)` / `i<=B` 的数值常量、或 `for(x of [...])` 的字面量数组元素数推断，
 *    无法推断时记为 1 并在 loop_notes 中标注 unknown（此时估算为下限）。
 *  - 报告中一律标注为静态启发式指标。
 */
const fs = require('fs');

function stripCommentsAndStrings(src) {
  let out = '';
  let i = 0;
  const n = src.length;
  while (i < n) {
    const c = src[i];
    const c2 = src[i + 1];
    if (c === '/' && c2 === '/') {
      while (i < n && src[i] !== '\n') i++;
      continue;
    }
    if (c === '/' && c2 === '*') {
      i += 2;
      while (i < n && !(src[i] === '*' && src[i + 1] === '/')) i++;
      i += 2;
      continue;
    }
    if (c === '"' || c === "'" || c === '`') {
      const q = c;
      i++;
      while (i < n) {
        if (src[i] === '\\') { i += 2; continue; }
        if (src[i] === q) { i++; break; }
        i++;
      }
      out += ' "" ';
      continue;
    }
    out += c;
    i++;
  }
  return out;
}

/** 从 openIdx（指向 '{'）开始找配对的 '}'，返回其下标。 */
function matchBrace(code, openIdx) {
  let depth = 0;
  for (let i = openIdx; i < code.length; i++) {
    if (code[i] === '{') depth++;
    else if (code[i] === '}') {
      depth--;
      if (depth === 0) return i;
    }
  }
  return -1;
}

/** 统计字面量数组中顶层元素个数（code[start] === '['）。 */
function countArrayElems(code, start) {
  let depth = 0, count = 0, seenContent = false;
  for (let i = start; i < code.length; i++) {
    const ch = code[i];
    if ('([{'.includes(ch)) depth++;
    else if (')]}'.includes(ch)) {
      depth--;
      if (depth === 0) return seenContent ? count + 1 : 0;
    } else if (ch === ',' && depth === 1) {
      count++;
      seenContent = true;
    } else if (!/\s/.test(ch) && depth === 1) {
      seenContent = true;
    }
  }
  return -1;
}

/** 找出所有循环，返回 [{bodyStart, bodyEnd, iterations|null, kind, header}] */
function findLoops(code) {
  const loops = [];
  const re = /\bfor\s*\(/g;
  let m;
  while ((m = re.exec(code)) !== null) {
    // 找到 for( ... ) 的右括号
    const openParen = m.index + m[0].length - 1;
    let depth = 0, closeIdx = -1;
    for (let i = openParen; i < code.length; i++) {
      if (code[i] === '(') depth++;
      else if (code[i] === ')') { depth--; if (depth === 0) { closeIdx = i; break; } }
    }
    if (closeIdx < 0) continue;
    const header = code.slice(openParen + 1, closeIdx).trim();

    // 循环体：可能是 { ... } 或单语句
    let j = closeIdx + 1;
    while (j < code.length && /\s/.test(code[j])) j++;
    let bodyStart, bodyEnd;
    if (code[j] === '{') {
      bodyStart = j;
      bodyEnd = matchBrace(code, j);
      if (bodyEnd < 0) continue;
    } else {
      bodyStart = j;
      let d = 0; bodyEnd = code.length - 1;
      for (let k = j; k < code.length; k++) {
        if ('([{'.includes(code[k])) d++;
        else if (')]}'.includes(code[k])) { d--; if (d < 0) { bodyEnd = k; break; } }
        else if (code[k] === ';' && d === 0) { bodyEnd = k; break; }
      }
    }

    // 推断迭代次数
    let iterations = null;
    let kind = 'for3';
    // 形式1: for (let i = A; i </<= B; i++)
    const m1 = header.match(/^(?:let|var|const)?\s*\w+\s*=\s*(-?\d+(?:\.\d+)?)\s*;\s*\w+\s*([<>]=?)\s*(-?\d+(?:\.\d+)?)\s*;/);
    if (m1) {
      const A = Number(m1[1]), op = m1[2], B = Number(m1[3]);
      const span = Math.abs(B - A);
      if (op === '<' || op === '>') iterations = Math.ceil(span);
      else iterations = Math.floor(span) + 1;
      // 反向循环 i-- 也可估计
    }
    // 形式2: for (const x of [ ... ]) / for (const x in ...)
    if (iterations === null) {
      const m2 = header.match(/^(?:let|var|const)?\s*\w+\s+of\s+(.*)$/s);
      if (m2) {
        kind = 'forOf';
        const expr = m2[1].trim();
        if (expr.startsWith('[')) {
          // 定位内联数组在 code 中的起点（从循环头之后开始搜索）
          const startIdx = code.indexOf('[', closeIdx - expr.length);
          if (startIdx >= 0) {
            const c2 = countArrayElems(code, startIdx);
            if (c2 > 0) iterations = c2;
          }
        } else {
          // 标识符：尝试在代码中找到 const <id> = [ ... ]
          const idm = expr.match(/^\w+/);
          if (idm) {
            const arrRe = new RegExp('(?:const|let|var)\\s+' + idm[0] + '\\s*=\\s*\\[');
            const am = arrRe.exec(code);
            if (am) {
              const startIdx = code.indexOf('[', am.index);
              const c3 = countArrayElems(code, startIdx);
              if (c3 > 0) iterations = c3;
            }
          }
        }
      }
    }
    // 形式3: Array.from({ length: N })  —— 把循环体识别为该调用之后的 forEach 略过，单独处理
    if (iterations === null) {
      const m3 = header.match(/length\s*:\s*(\d+)/);
      if (m3) iterations = Number(m3[1]);
    }

    loops.push({ bodyStart, bodyEnd, iterations, kind, header: header.slice(0, 90) });
  }
  return loops;
}

/** 计数 code[from,to] 中匹配 re 的次数 */
function countIn(code, re, from, to) {
  const seg = code.slice(from, to + 1);
  const g = new RegExp(re.source, re.flags.includes('g') ? re.flags : re.flags + 'g');
  const m = seg.match(g);
  return m ? m.length : 0;
}

const path = process.argv[2];
const raw = fs.readFileSync(path, 'utf8');
const code = stripCommentsAndStrings(raw);

const res = { file: path, raw_lines: raw.split('\n').length };

// ---- 渲染器 / 相机 ----
const rendererTypes = ['WebGLRenderer', 'WebGL1Renderer'].filter((t) =>
  new RegExp('new\\s+THREE\\.' + t + '\\s*\\(').test(code));
res.renderer_types = rendererTypes;
res.n_renderer = rendererTypes.length;

const camTypes = ['PerspectiveCamera', 'OrthographicCamera'].filter((t) =>
  new RegExp('new\\s+THREE\\.' + t + '\\s*\\(').test(code));
res.camera_types = camTypes;
res.n_camera = camTypes.length;

// ---- 光源（循环感知）----
const lightClasses = ['AmbientLight', 'HemisphereLight', 'DirectionalLight', 'PointLight',
  'SpotLight', 'RectAreaLight'];
const loops = findLoops(code);

function countedTotal(baseRe) {
  // 循环外计数 + 循环内计数 × 迭代次数
  let total = 0;
  let inLoopSum = 0;
  const positions = [];
  const g = new RegExp(baseRe.source, 'g');
  let mm;
  while ((mm = g.exec(code)) !== null) positions.push(mm.index);
  for (const p of positions) {
    let inLoop = false;
    for (const L of loops) {
      if (p >= L.bodyStart && p <= L.bodyEnd) {
        inLoop = true;
        total += (L.iterations === null ? 1 : L.iterations);
        inLoopSum++;
        break;
      }
    }
    if (!inLoop) total += 1;
  }
  return { total, in_loops: inLoopSum, base: positions.length };
}

const lightCounts = {};
let n_light_total = 0;
for (const t of lightClasses) {
  const c = countedTotal(new RegExp('new\\s+THREE\\.' + t + '\\s*\\('));
  if (c.base > 0) {
    lightCounts[t] = c.total;
    n_light_total += c.total;
  }
}
res.light_type_counts = lightCounts;
res.light_types = Object.keys(lightCounts);
res.n_light_types = Object.keys(lightCounts).length;
res.n_lights_total = n_light_total;
res.n_pointlight = countedTotal(/new\s+THREE\.PointLight\s*\(/).total;
res.n_directional = countedTotal(/new\s+THREE\.DirectionalLight\s*\(/).total;

res.n_requestanimationframe = (code.match(/requestAnimationFrame/g) || []).length;
res.n_renderer_render = (code.match(/\.render\s*\(\s*\w+\s*,\s*\w+\s*\)/g) || []).length;

const matTypes = ['MeshStandardMaterial', 'MeshPhysicalMaterial', 'MeshPhongMaterial',
  'MeshLambertMaterial', 'MeshBasicMaterial', 'MeshNormalMaterial', 'MeshToonMaterial']
  .filter((t) => new RegExp('new\\s+THREE\\.' + t + '\\s*\\(').test(code));
res.material_types = matTypes;
res.n_material_types = matTypes.length;

// ---- Mesh / 几何体数量（循环感知估算）----
const geoClasses = ['BoxGeometry', 'SphereGeometry', 'CylinderGeometry', 'ConeGeometry',
  'TorusGeometry', 'TorusKnotGeometry', 'PlaneGeometry', 'CircleGeometry', 'RingGeometry',
  'IcosahedronGeometry', 'OctahedronGeometry', 'DodecahedronGeometry', 'TetrahedronGeometry',
  'CapsuleGeometry', 'LatheGeometry', 'ExtrudeGeometry', 'ShapeGeometry'];
const geoCounts = {};
let n_geo_total = 0, n_geo_raw = 0;
for (const gcl of geoClasses) {
  const c = countedTotal(new RegExp('new\\s+THREE\\.' + gcl + '\\s*\\('));
  if (c.base > 0) {
    geoCounts[gcl] = { est: c.total, raw: c.base, in_loops: c.in_loops };
    n_geo_total += c.total;
    n_geo_raw += c.base;
  }
}
const meshC = countedTotal(/new\s+THREE\.Mesh\s*\(/);
res.geometry_counts = geoCounts;
res.n_geometry_ctor = n_geo_total;      // 循环感知估算
res.n_geometry_ctor_raw = n_geo_raw;    // 源码中构造点个数
res.n_mesh_ctor = meshC.total;
res.mesh_estimate = Math.max(n_geo_total, meshC.total);
res.mesh_estimate_raw = Math.max(n_geo_raw, meshC.base);
res.loop_notes = loops.map((L) => ({
  header: L.header, kind: L.kind, iterations: L.iterations,
}));
res.n_loops = loops.length;
res.loops_unknown_iters = loops.filter((L) => L.iterations === null).length;

// ---- 废弃 / 过时 API ----
const deprecatedPatterns = {
  'THREE.Geometry': /new\s+THREE\.Geometry\s*\(|THREE\.Geometry\b/,
  'THREE.Face3': /THREE\.Face3\b/,
  'outputEncoding': /\.outputEncoding\b/,
  'sRGBEncoding': /THREE\.sRGBEncoding\b|\.sRGBEncoding\b/,
  'physicallyCorrectLights': /physicallyCorrectLights/,
  'LinearEncoding': /THREE\.LinearEncoding\b/,
  'gammaFactor': /gammaFactor/,
  'useLegacyLights': /useLegacyLights/,
  'MeshFaceMaterial': /MeshFaceMaterial/,
  'MultiMaterial': /MultiMaterial/,
  'shadowMapEnabled': /shadowMapEnabled\b/,
  'vertexColors_bool': /vertexColors\s*:\s*(true|false)/,
};
res.deprecated = [];
for (const [name, re] of Object.entries(deprecatedPatterns)) {
  if (re.test(code)) res.deprecated.push(name);
}
res.uses_srgb_color_space = /SRGBColorSpace/.test(code);
res.uses_tone_mapping = /toneMapping/.test(code);

// ---- 相机位置与朝向 ----
const camVarM = code.match(/(?:const|let|var)\s+(\w+)\s*=\s*new\s+THREE\.(?:Perspective|Orthographic)Camera/) ||
                code.match(/(\w+)\s*=\s*new\s+THREE\.(?:Perspective|Orthographic)Camera/);
const camVar = camVarM ? camVarM[1] : null;
res.camera_var = camVar;

function nums(str) { return (str.match(/-?\d+(?:\.\d+)?/g) || []).map(Number); }

function findPosVar(code, camVar) {
  let m = code.match(new RegExp('\\b' + camVar + '\\s*\\.position\\s*\\.set\\s*\\(([^)]*)\\)'));
  if (m) return nums(m[1]).slice(0, 3);
  const xs = code.match(new RegExp('\\b' + camVar + '\\s*\\.position\\.x\\s*=\\s*([^;]+)'));
  const ys = code.match(new RegExp('\\b' + camVar + '\\s*\\.position\\.y\\s*=\\s*([^;]+)'));
  const zs = code.match(new RegExp('\\b' + camVar + '\\s*\\.position\\.z\\s*=\\s*([^;]+)'));
  if (xs && ys && zs) {
    const a = nums(xs[1])[0], b = nums(ys[1])[0], c = nums(zs[1])[0];
    if ([a, b, c].every((v) => Number.isFinite(v))) return [a, b, c];
  }
  return null;
}

let pos = null, look = null;
if (camVar) {
  pos = findPosVar(code, camVar);
  const m = code.match(new RegExp('\\b' + camVar + '\\s*\\.lookAt\\s*\\(([^)]*)\\)'));
  if (m) look = nums(m[1]).slice(0, 3);
}
// 兜底：任何 camera.position.set / camera.lookAt（变量名可能不同）
if (!pos) {
  const m2 = code.match(/\bcamera\s*\.position\.set\s*\(([^)]*)\)/);
  if (m2) pos = nums(m2[1]).slice(0, 3);
}
if (!look) {
  const m3 = code.match(/\bcamera\s*\.lookAt\s*\(\s*new\s+THREE\.Vector3\s*\(([^)]*)\)/);
  if (m3) look = nums(m3[1]).slice(0, 3);
  if (!look) {
    const m4 = code.match(/\bcamera\s*\.lookAt\s*\(([^)]*)\)/);
    if (m4) look = nums(m4[1]).slice(0, 3);
  }
}
res.camera_position = pos;
res.camera_pos_norm = pos && pos.length === 3
  ? Math.sqrt(pos.reduce((a, b) => a + b * b, 0)) : null;
res.camera_lookat = look;
res.camera_lookat_max_abs = look && look.length === 3
  ? Math.max(...look.map(Math.abs)) : null;

// ---- 支撑面（启发式，基于「变量追踪」）----
// 思路：先找水平几何体变量（PlaneGeometry/CircleGeometry/薄 BoxGeometry），
// 再找用该几何体构造的 Mesh 变量名，最后只在这些变量上解析 position.y 与 rotation.x。
function findGroundInfo(code) {
  const groundGeoVars = new Set();
  const directGeoms = [];
  const geoRe = /(?:const|let|var)\s+(\w+)\s*=\s*new\s+THREE\.(PlaneGeometry|CircleGeometry)\s*\(/g;
  let m;
  while ((m = geoRe.exec(code)) !== null) groundGeoVars.add(m[1]);
  const thinBoxRe = /(?:const|let|var)\s+(\w+)\s*=\s*new\s+THREE\.BoxGeometry\s*\(\s*([^,]+),\s*([^,]+),\s*([^)]+)\)/g;
  while ((m = thinBoxRe.exec(code)) !== null) {
    const h = nums(m[2])[0], d = nums(m[3])[0];
    if (Number.isFinite(h) && h <= 1.0 && Number.isFinite(d) && d <= 1.0) groundGeoVars.add(m[1]);
  }
  // 直接内联 new THREE.Mesh(new THREE.PlaneGeometry(...))
  if (/new\s+THREE\.Mesh\s*\(\s*new\s+THREE\.(PlaneGeometry|CircleGeometry)/.test(code)) {
    directGeoms.push(true);
  }
  // 用地面几何体构造的 Mesh 变量
  const meshVars = new Set();
  for (const gv of groundGeoVars) {
    const re = new RegExp('(?:const|let|var)\\s+(\\w+)\\s*=\\s*new\\s+THREE\\.Mesh\\s*\\(\\s*' + gv + '\\b', 'g');
    while ((m = re.exec(code)) !== null) meshVars.add(m[1]);
  }
  const hasGroundGeo = groundGeoVars.size > 0 || directGeoms.length > 0;

  let yv = null, rot = false;
  const targets = new Set([...meshVars, ...groundGeoVars]);
  for (const t of targets) {
    const mSet = code.match(new RegExp('\\b' + t + '\\s*\\.position\\.set\\s*\\(([^)]*)\\)'));
    if (mSet) {
      const n = nums(mSet[1]);
      // position.set(x, y, z)：约定 z 轴为世界"上"方向时取第 2 个分量；Object3D 的 y 即第 2 个
      if (n.length >= 2 && yv === null) yv = Math.abs(n[1]);
    }
    const mY = code.match(new RegExp('\\b' + t + '\\s*\\.position\\.y\\s*=\\s*([^;]+)'));
    if (mY) {
      const n = nums(mY[1]);
      if (n.length && yv === null) yv = Math.abs(n[0]);
    }
    const mRot = code.match(new RegExp('\\b' + t + '\\s*\\.rotation\\.x\\s*=\\s*([^;]+)'));
    if (mRot && /-\s*Math\.PI\s*\/\s*2|1\.5\s*70?\d*/.test(mRot[1])) rot = true;
    if (new RegExp('\\b' + t + '\\s*\\.rotateX\\s*\\(\\s*-').test(code)) rot = true;
  }
  return { has_ground_geometry: hasGroundGeo, ground_y: yv, rotated: rot,
           n_ground_geo_vars: groundGeoVars.size, mesh_vars: [...meshVars] };
}
const ginfo = findGroundInfo(code);
res.has_ground_geometry = ginfo.has_ground_geometry;
res.ground_rotated_plane = ginfo.rotated;
res.ground_y_hint = ginfo.ground_y;
res.ground_mesh_vars = ginfo.mesh_vars;
const jsLines = raw.split('\n').filter((l) => l.trim().length > 0).length;
res.code_lines_nonblank = jsLines;
res.code_chars = raw.length;

console.log(JSON.stringify(res));
