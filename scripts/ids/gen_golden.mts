// Genera el «golden» de nuwa-ids con la versión TypeScript del BFF (main), para comparar el port a Python.
// Uso: node gen.mts <dir de lib/ids> <fixtures.json> <salida.json>
import { readFileSync, writeFileSync } from 'node:fs';

const [libDir, fixturesPath, outPath] = process.argv.slice(2);
const ids = await import(`${libDir}/index.ts`);
const { validateId, identify, findIdentifiers, compareWithSubject, splitFullName, rfcPersonKeys, curpKeys, rfcCompanyKeys, DEFINITIONS } = ids;
const cat = JSON.parse(readFileSync(`${libDir}/rules/catalogo.json`, 'utf8'));
const fixtures: { code: string; value: string }[] = JSON.parse(readFileSync(fixturesPath, 'utf8'));

// PRNG determinista (mulberry32) para que el golden sea reproducible.
let seed = 20261227;
const rnd = () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const pick = <T,>(a: T[]): T => a[Math.floor(rnd() * a.length)];

const byCode = new Map(DEFINITIONS.map((d: any) => [d.code, d]));
const examples: { code: string; value: string }[] = cat.identificadores.map((e: any) => ({ code: e.code, value: e.ejemplo }));

// A. validateId: todos los fixtures + ejemplos y variantes (minúsculas, espacios, guiones).
const validate: any[] = [];
const vInputs: { code: string; value: string }[] = [...fixtures.map((f) => ({ code: f.code, value: f.value }))];
for (const e of examples) {
  vInputs.push(e, { code: e.code, value: e.value.toLowerCase() }, { code: e.code, value: ` ${e.value} ` },
    { code: e.code, value: e.value.replace(/[-.\s]/g, '') }, { code: e.code, value: e.value.slice(0, -1) });
  for (const other of [pick(examples), pick(examples), pick(examples)]) vInputs.push({ code: e.code, value: other.value });
}
for (const i of vInputs) validate.push({ in: i, out: validateId(i.code, i.value) });

// B. identify: un cuarto de los fixtures y los ejemplos.
const identifyCases: any[] = [];
const iValues = [...fixtures.filter((_, k) => k % 4 === 0).map((f) => f.value), ...examples.map((e) => e.value), ...examples.map((e) => byCode.get(e.code)!.format ? byCode.get(e.code)!.format(validateId(e.code, e.value).normalized) : e.value)];
const optsList: any[] = [{}, { countries: ['MX'] }, { countries: ['AR', 'BR'], includeInternational: false }, { entity: 'empresa' }, { codes: ['MX_RFC_PF', 'MX_CURP', 'LEI'] }];
iValues.forEach((v, k) => { const opts = optsList[k % optsList.length]; identifyCases.push({ in: { value: v, opts }, out: identify(v, opts) }); });

// C. findIdentifiers: textos con y sin palabra clave, varios IDs por texto, opciones distintas.
const fillers = ['Según la nota publicada,', 'El expediente indica que', 'En la lista aparece', 'Reportó la autoridad:', 'Datos del registro —', 'Señalado en Panamá Papers;'];
const texts: string[] = [
  'Pedido número 123456789 entregado.',
  'Employer Identification Number (EIN): 12-3456789',
  'Juan Pérez García, CURP PEGJ800101HDFRRN03, accionista de Grupo Bimbo (RFC GBI810615RI8). En Argentina figura con CUIT 20-12345678-6.',
  'Peña Nieto, R.F.C.: PEGJ-800101-AB6; tel. 5512345678; C.P. 06600.',
];
for (const e of examples) {
  const d: any = byCode.get(e.code);
  const kw = d.keywords[0];
  texts.push(`${pick(fillers)} ${kw} ${e.value}, según consta.`);
  texts.push(`${pick(fillers)} el número ${e.value} aparece sin más datos.`);
  texts.push(`${e.value}`);
}
for (let k = 0; k < 150; k++) {
  const parts: string[] = [];
  for (let j = 0; j < 4; j++) {
    const e = pick(examples); const d: any = byCode.get(e.code);
    const f = fixtures[Math.floor(rnd() * fixtures.length)];
    parts.push(rnd() < 0.5 ? `${pick(d.keywords)}: ${e.value}` : `${pick(fillers)} ${rnd() < 0.5 ? pick((byCode.get(f.code) as any).keywords) : 'folio'} ${f.value}`);
  }
  texts.push(parts.join(' · '));
}
const fOpts: any[] = [{}, { includeWeak: true }, { countries: ['MX', 'US'] }, { entity: 'persona', contextWindow: 15 }, { countries: ['ES', 'FR', 'DE', 'GB'], includeInternational: false }];
const find: any[] = [];
texts.forEach((t, k) => { for (const opts of [fOpts[0], fOpts[k % fOpts.length]]) find.push({ in: { text: t, opts }, out: findIdentifiers(t, opts) }); });

// D. compareWithSubject.
const names = ['Juan Pérez García', 'María de la Luz Hernández de la Cruz', 'José Antonio Ñúñez Ibarra', 'Ana Smith', 'Ofelia Pueblo Torres',
  'ERIKSSON ANNA MARIA', 'Mc Donald Juan', 'Li Wei', 'Grupo Bimbo, S.A.B. de C.V.', 'Teléfonos de México, S.A.B. de C.V.', 'I.B.M. de México, S. de R.L.'];
const dates = ['1980-01-01', '1975-03-02', '1974-08-12', '1988-07-26', '2001-02-29', '1990-12-31', 'x'];
const subjects: any[] = [{}, { tipo: 'persona' }, { tipo: 'empresa' },
  { nombre: 'Juan Pérez García', fechaNacimiento: '1980-01-01', sexo: 'M', entidadNacimiento: 'Ciudad de México' },
  { nombre: 'Juan Pérez García', fechaNacimiento: '1975-03-02' }, { nombre: 'Grupo Bimbo', tipo: 'empresa', fechaConstitucion: '1981-06-15' },
  { nombres: 'Juan', apellidoPaterno: 'Pérez', apellidoMaterno: 'García', sexo: 'F', entidadNacimiento: 'JC' },
  { nombre: 'Anna Maria Eriksson', fechaNacimiento: '1974-08-12', sexo: 'F' }, { ids: { AR_DNI: '12.345.679' } }, { ids: { AR_DNI: '12345678' } },
];
for (let k = 0; k < 60; k++) subjects.push({ nombre: pick(names), fechaNacimiento: pick(dates), sexo: pick(['M', 'F']), tipo: pick(['persona', 'empresa', undefined]) });
const compare: any[] = [];
const cInputs: { code: string; value: string }[] = [...examples,
  { code: 'MX_RFC_PF', value: 'PEGJ800101AB6' }, { code: 'MRZ_TD3', value: 'P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<\nL898902C36UTO7408122F1204159ZE184226B<<<<<10' },
  { code: 'MRZ_TD1', value: 'I<UTOD231458907<<<<<<<<<<<<<<<\n7408122F1204159UTO<<<<<<<<<<<6\nERIKSSON<<ANNA<MARIA<<<<<<<<<<' },
  ...fixtures.filter((_, k) => k % 25 === 0).map((f) => ({ code: f.code, value: f.value }))];
cInputs.forEach((i, k) => {
  const subs = [subjects[k % subjects.length], subjects[(k * 7 + 3) % subjects.length], subjects[3], subjects[0]];
  const m = validateId(i.code, i.value);
  for (const e of m.decoded.embedded ?? []) subs.push({ ids: { [e.code]: e.value } }, { ids: { [e.code]: e.value + '1' } });
  if (m.decoded.date) {
    const d = m.decoded.date; const y = d.year ?? 2000 + (d.yy ?? 0);
    const iso = `${y}-${String(d.month ?? 1).padStart(2, '0')}-${String(d.day ?? 1).padStart(2, '0')}`;
    subs.push({ fechaNacimiento: iso }, { fechaConstitucion: iso, tipo: 'empresa' }, { fechaNacimiento: `${y - 100}-01-01` });
  }
  for (const s of subs) compare.push({ in: { match: i, subject: s }, out: compareWithSubject(i, s) });
});

// E. Claves de nombre.
const personNames = [...names, 'Ángel de Jesús Martínez y Ruiz', 'Ma. Guadalupe López', 'J. Jesús Iñárritu', 'Luis Ng', 'De la O Pedro', 'Xóchitl Gálvez Ruiz', 'Iñaki Oñate', 'Pedro', ''];
const nameCases = personNames.map((n) => {
  const parts = splitFullName(n);
  return { in: n, out: { parts, rfc: parts.map((p: any) => rfcPersonKeys(p)), curp: parts.map((p: any) => curpKeys(p)) } };
});
const companies = ['Grupo Bimbo, S.A.B. de C.V.', 'CEMEX, S.A.B. de C.V.', 'Teléfonos de México, S.A.B. de C.V.', 'I.B.M. de México, S. de R.L. de C.V.',
  'Compañía Minera Autlán, S.A.B. de C.V.', 'Walmart de México', 'El Puerto de Liverpool, S.A.B. de C.V.', 'Sociedad Cooperativa La Cruz Azul, S.C.L.',
  'Banco Nacional de México, S.A., Institución de Banca Múltiple', 'Ñandú Logística S.A.P.I. de C.V.', 'A.B.C.', 'The Coca-Cola Export Corporation', 'SOFOM Crédito Real, S.A.B. de C.V., SOFOM, E.N.R.'];
const companyCases = companies.map((c) => ({ in: c, out: rfcCompanyKeys(c) }));

writeFileSync(outPath, JSON.stringify({ generated: new Date().toISOString(), validate, identify: identifyCases, find, compare, names: nameCases, companies: companyCases }));
console.log('validate', validate.length, 'identify', identifyCases.length, 'find', find.length, 'compare', compare.length, 'names', nameCases.length, 'companies', companyCases.length);
