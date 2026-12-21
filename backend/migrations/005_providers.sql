CREATE TABLE IF NOT EXISTS gateway_providers (
    id serial PRIMARY KEY,
    provider text UNIQUE NOT NULL,
    enabled boolean NOT NULL DEFAULT false,
    connected boolean NOT NULL DEFAULT true
);
INSERT INTO gateway_providers(provider,enabled) VALUES
    ('openai',true), ('bedrock',(SELECT bedrock FROM preferences))
ON CONFLICT (provider) DO NOTHING;
ALTER TABLE gateway_models DROP CONSTRAINT IF EXISTS gateway_models_provider_check;
