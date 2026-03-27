import type { CommittedCode, BufferState } from "../state/encode";

interface SearchInputProps {
  committed: CommittedCode[];
  buffer: BufferState | null;
  onInput: (char: string) => void;
  onHoverCode: (code: number) => void;
  onUnhover: () => void;
}

export function SearchInput({
  committed,
  buffer,
  onInput,
  onHoverCode,
  onUnhover,
}: SearchInputProps) {
  return (
    <div data-testid="search-input" style={{ display: "flex", alignItems: "center" }}>
      {committed.map((c, i) => (
        <span
          key={i}
          data-testid="committed-chip"
          style={{
            padding: "2px 4px",
            margin: "0 1px",
            borderRadius: "3px",
            backgroundColor: "#e0e0e0",
            cursor: "pointer",
          }}
          onMouseEnter={() => onHoverCode(c.code)}
          onMouseLeave={() => onUnhover()}
        >
          {c.suffix}
        </span>
      ))}
      <input
        data-testid="buffer-input"
        value={buffer?.text ?? ""}
        onChange={() => {
          // Handled via onKeyDown
        }}
        onKeyDown={(e) => {
          if (e.key.length === 1) {
            e.preventDefault();
            onInput(e.key);
          }
        }}
        style={{
          backgroundColor: buffer ? "#fff3cd" : undefined,
          border: "1px solid #ccc",
          outline: "none",
          flexGrow: 1,
        }}
      />
    </div>
  );
}
