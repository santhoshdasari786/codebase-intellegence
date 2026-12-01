import { Link } from 'react-router'

export function BackLink() {
  return (
    <Link to="/" className="text-accent underline underline-offset-2">
      Back to repositories
    </Link>
  )
}
