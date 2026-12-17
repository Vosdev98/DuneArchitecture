import { useState } from 'react';
import { features } from './registry';

export function Shell() {
  const [activeId, setActiveId] = useState(features[0]?.id);
  const active = features.find((feature) => feature.id === activeId);
  return (
    <>
      <nav>
        {features.map((feature) => (
          <button
            key={feature.id}
            type="button"
            aria-current={feature.id === activeId ? 'page' : undefined}
            onClick={() => setActiveId(feature.id)}
          >
            {feature.title}
          </button>
        ))}
      </nav>
      <main>{active ? <active.Component /> : <p>No features yet.</p>}</main>
    </>
  );
}
