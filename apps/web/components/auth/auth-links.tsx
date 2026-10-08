import Link from "next/link"

const linkClass =
  "rounded-sm font-medium text-ink underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"

export function AuthLinks({
  primary,
  secondary,
}: {
  primary?: { href: string; label: string }
  secondary: { prompt: string; href: string; label: string }
}) {
  return (
    <>
      {primary ? (
        <p>
          <Link href={primary.href} className={linkClass}>
            {primary.label}
          </Link>
        </p>
      ) : null}
      <p>
        {secondary.prompt}{" "}
        <Link href={secondary.href} className={linkClass}>
          {secondary.label}
        </Link>
      </p>
    </>
  )
}
