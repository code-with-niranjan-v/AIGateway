CREATE TABLE IF NOT EXISTS gateway_models (
    id serial PRIMARY KEY,
    model text UNIQUE NOT NULL,
    provider text NOT NULL CHECK (provider IN ('openai','bedrock')),
    input_rate integer NOT NULL CHECK (input_rate > 0),
    output_rate integer NOT NULL CHECK (output_rate > 0)
);
-- Rates in nano-USD per token.
INSERT INTO gateway_models(model,provider,input_rate,output_rate) VALUES
 ('gpt-4o-mini','openai',150,600),
 ('gpt-4.1-mini','openai',400,1600),
 ('anthropic.claude-sonnet-4-6','bedrock',3000,15000),
 ('anthropic.claude-haiku-4-5','bedrock',1000,5000)
ON CONFLICT (model) DO NOTHING;
