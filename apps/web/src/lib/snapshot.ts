import path from 'path';
import fs from 'fs/promises';
import { asyncBufferFromFile, parquetReadObjects } from 'hyparquet';

type SyntheticRow = {
  rowId: string;
  label: string;
  value: string;
};

class ErrNotAFile extends Error {
  constructor(path: string) {
    super(`Archive "${path}" is not a file.`);
  }
}

export async function readSnapshot(src: string): Promise<SyntheticRow[]> {
  const resolved = path.resolve(process.cwd(), src);
  try {
    const stats = await fs.stat(resolved);
    if (!stats.isFile()) {
      throw new ErrNotAFile(resolved);
    }
  } catch (error: any) {
    if (error?.code === 'ENOENT') {
      throw new Error(`File ${resolved} not found. Run the fixture writer command.`);
    } else if (error instanceof ErrNotAFile) {
      throw error;
    } else {
      throw new Error(`Failed to access file system: ${error.message}`);
    }
  }

  const buffer = await asyncBufferFromFile(src);
  const records = await parquetReadObjects({ file: buffer });

  const rows = records.map((row, ix) => {
    const { row_id, label, value } = row;
    if (typeof row_id !== 'bigint') {
      throw new Error(`Invalid rows[${ix}].row_id: ${row_id} (expected bigint)`);
    }
    if (typeof label !== 'string') {
      throw new Error(`Invalid rows[${ix}].label: ${label} (expected string)`);
    }
    if (typeof value !== 'bigint') {
      throw new Error(`Invalid rows[${ix}].value: ${value} (expected bigint)`);
    }
    return {
      rowId: String(row_id),
      label: String(label),
      value: String(value),
    };
  });
  return rows;
}
