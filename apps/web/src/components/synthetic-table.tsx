import { readSnapshot } from '@/lib/snapshot';

export async function SyntheticTable({ src }: { src: string }) {
  const rows = await readSnapshot(src);
  return (
    <table id="synthetic-table">
      <thead>
        <tr>
          <th>row_id</th>
          <th>label</th>
          <th>value</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.rowId}>
            <td>{row.rowId}</td>
            <td>{row.label}</td>
            <td>{row.value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
