'use client';

import type { TutorAgentReply } from '@/api';
import { MetadataBadge } from '@/components/portal/badges';
import { Equation, LearningImage } from './learning-media';

export function TutorVisualAid({
  visual,
}: {
  visual: TutorAgentReply['visuals'][number];
}) {
  const official = visual.visualType === 'official_source';
  // Only protected, reauthorised stored-asset endpoints can become chat images.
  if (
    visual.contentUrl &&
    !/^\/api\/v1\/tutoring\/sessions\/[a-zA-Z0-9_-]+\/(?:approved-visuals|media)\/[a-f0-9-]+$/.test(
      visual.contentUrl,
    )
  )
    return null;
  return (
    <article
      className={`tutor-visual tutor-visual-${visual.visualType}`}
      aria-label={`${official ? 'Official source visual' : 'Explanatory visual'}: ${visual.title}`}
    >
      <header>
        <MetadataBadge>
          {official ? 'OFFICIAL SOURCE' : 'EXPLANATORY AID'}
        </MetadataBadge>
        <h3>{visual.title}</h3>
      </header>
      {visual.equation ? (
        <Equation value={visual.equation} />
      ) : visual.contentUrl ? (
        <LearningImage
          src={visual.contentUrl}
          description={visual.altText}
          title={visual.title}
        />
      ) : null}
      <p className="visual-fallback">
        <strong>Text alternative:</strong> {visual.readableFallback}
      </p>
      <small>
        {visual.sourceLabel}.{' '}
        {official
          ? 'Use this as source evidence.'
          : 'This supports understanding and does not replace the official source.'}
      </small>
      <details>
        <summary>Asset provenance</summary>
        <dl>
          {Object.entries(visual.provenance)
            .filter(([, value]) => value !== null && value !== '')
            .map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{formatProvenance(value)}</dd>
              </div>
            ))}
        </dl>
      </details>
    </article>
  );
}

function formatProvenance(value: unknown) {
  if (typeof value === 'string') return value;
  if (typeof value === 'number' || typeof value === 'boolean')
    return value.toString();
  return JSON.stringify(value);
}
