interface NeighborEntry {
  code: number;
  suffix: string;
  similarity: number;
}

interface NeighborViewProps {
  neighbors: NeighborEntry[];
}

export function NeighborView({ neighbors }: NeighborViewProps) {
  return (
    <div>
      {neighbors.map((n) => (
        <span key={n.code}>
          {n.suffix} ({n.similarity.toFixed(2)})
        </span>
      ))}
    </div>
  );
}
