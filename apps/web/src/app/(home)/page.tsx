import Link from 'next/link';

export default function HomePage() {
  return (
    <div className="flex flex-col justify-center text-center flex-1">
      <p>
        <Link href="/docs/synthetic" className="font-medium underline">
          Synthetic
        </Link>
      </p>
    </div>
  );
}
