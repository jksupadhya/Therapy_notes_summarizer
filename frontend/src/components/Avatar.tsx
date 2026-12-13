/** Profile picture, or the person's initials when there is none. */
export default function Avatar({ name, photo, size = 64 }: { name: string; photo?: string; size?: number }) {
  const initials =
    (name || "?")
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase() || "")
      .join("") || "?";
  return (
    <span className="avatar" style={{ ["--avatar-size" as string]: `${size}px` }} aria-label={name}>
      {photo ? <img src={photo} alt={`${name} profile picture`} /> : initials}
    </span>
  );
}
