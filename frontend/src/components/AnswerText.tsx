import type { ReactNode } from "react";

/** Inline: **bold**, `code`, _italic_. Builds React elements (no innerHTML), so text from
 *  patient records can never inject markup. */
function inline(text: string, keyBase: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|_[^_]+_)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    const k = `${keyBase}-${i++}`;
    if (tok.startsWith("**")) out.push(<strong key={k}>{tok.slice(2, -2)}</strong>);
    else if (tok.startsWith("`")) out.push(<code key={k}>{tok.slice(1, -1)}</code>);
    else out.push(<em key={k}>{tok.slice(1, -1)}</em>);
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const cell = { padding: "0.35rem 0.6rem", borderBottom: "1px solid var(--border)", textAlign: "left" as const };

/** Renders the small markdown subset QnA answers use: ### headings, bullets, tables, ---. */
export default function AnswerText({ text }: { text: string }) {
  const lines = (text || "").split("\n");
  const blocks: ReactNode[] = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const k = `b${i}`;
    if (/^\s*\|.*\|\s*$/.test(line)) {
      const rows: string[][] = [];
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) {
        if (!/^\s*\|[\s:|-]+\|\s*$/.test(lines[i])) rows.push(lines[i].trim().slice(1, -1).split("|").map((c) => c.trim()));
        i++;
      }
      i--;
      const [head, ...body] = rows;
      blocks.push(
        <div key={k} style={{ overflowX: "auto", margin: "0.4rem 0" }}>
          <table style={{ borderCollapse: "collapse", fontSize: "0.9rem", minWidth: "100%" }}>
            <thead>
              <tr>{head?.map((h, j) => <th key={j} style={cell}>{inline(h, `${k}h${j}`)}</th>)}</tr>
            </thead>
            <tbody>
              {body.map((r, ri) => (
                <tr key={ri}>{r.map((c, j) => <td key={j} style={cell}>{inline(c, `${k}r${ri}c${j}`)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    } else if (/^\s*---+\s*$/.test(line)) {
      blocks.push(<hr key={k} style={{ border: 0, borderTop: "1px solid var(--border)", margin: "0.75rem 0" }} />);
    } else if (/^#{1,4}\s/.test(line)) {
      blocks.push(
        <div key={k} style={{ fontWeight: 700, fontSize: "1.02rem", margin: "0.3rem 0" }}>
          {inline(line.replace(/^#+\s*/, ""), k)}
        </div>
      );
    } else if (!line.trim()) {
      blocks.push(<div key={k} style={{ height: "0.5rem" }} />);
    } else {
      blocks.push(<div key={k}>{inline(line, k)}</div>);
    }
  }
  return <div style={{ marginTop: "0.5rem", color: "var(--text)", lineHeight: 1.6 }}>{blocks}</div>;
}
