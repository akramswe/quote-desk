from dataclasses import dataclass


def spec(name, description, **properties):
    return {"name": name, "description": description, "input_schema": {
        "type": "object", "properties": properties, "required": list(properties),
        "additionalProperties": False}}


TEXT = {"type": "string", "minLength": 1, "maxLength": 500}
TOOLS = [
    spec("get_customer", "Look up an existing customer by exact ID.", customer_id=TEXT),
    spec("get_product", "Get catalog price in cents, stock and estimated lead time.", sku=TEXT),
    spec("search_policies", "Retrieve relevant company policy passages and source IDs.", query=TEXT),
    spec("create_draft", "Create one pending quotation per request. Does not approve or send it.",
         customer_id=TEXT, sku=TEXT, quantity={"type": "integer", "minimum": 1, "maximum": 10000}),
    spec("get_draft", "Read the draft already created for the current request."),
]
SCHEMAS = {tool['name']: tool['input_schema'] for tool in TOOLS}


def validate(name, args):
    if name not in SCHEMAS or not isinstance(args, dict):
        raise ValueError("Tool not allowed")
    properties = SCHEMAS[name]['properties']
    if set(args) != set(properties):
        raise ValueError("Unexpected or missing tool arguments")
    for key, rule in properties.items():
        value = args[key]
        if rule['type'] == 'string' and (not isinstance(value, str) or not 1 <= len(value.strip()) <= 500):
            raise ValueError(f"Invalid {key}")
        if rule['type'] == 'integer' and (type(value) is not int or not 1 <= value <= 10000):
            raise ValueError(f"Invalid {key}")


@dataclass
class BusinessTools:
    store: object
    index: object
    run_id: str

    def call(self, name, args):
        validate(name, args)
        self.store.event(self.run_id, 'tool_call', name)
        if name == 'get_customer':
            return self.store.customer(args['customer_id']) or {"error": "Unknown customer"}
        if name == 'get_product':
            return self.store.product(args['sku']) or {"error": "Unknown product"}
        if name == 'search_policies':
            return self.index.search(args['query'])
        if name == 'get_draft':
            return self.store.quote_for_run(self.run_id) or {"status": "no_draft"}
        return self.store.draft(self.run_id, **args)
