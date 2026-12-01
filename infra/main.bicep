// Deployed into the existing Foundry resource group (AZURE_RESOURCE_GROUP = FOUNDRY_RESOURCE_GROUP):
// the deployer's rights stop at that group (spec 4.4, open question 7). Never run azd down here.
targetScope = 'resourceGroup'

@minLength(1)
@description('azd environment name, for example rde-demo')
param environmentName string

@minLength(1)
param location string

@description('Existing Foundry resource name (FOUNDRY_ACCOUNT_NAME), in this resource group')
param foundryAccountName string

param foundryProjectEndpoint string
param azureOpenAiEndpoint string
param llmDeployment string

@description('Optional, for example deal_checker=fallback')
param agentBackends string = ''

var tags = { 'azd-env-name': environmentName, project: 'reinvention-driver-elite' }
var token = toLower(uniqueString(resourceGroup().id, environmentName, location))

module app 'app.bicep' = {
  name: 'app'
  params: {
    location: location
    tags: tags
    token: token
    foundryProjectEndpoint: foundryProjectEndpoint
    azureOpenAiEndpoint: azureOpenAiEndpoint
    llmDeployment: llmDeployment
    agentBackends: agentBackends
  }
}

module foundryRoles 'foundry-roles.bicep' = {
  name: 'foundry-roles'
  params: {
    foundryAccountName: foundryAccountName
    principalId: app.outputs.identityPrincipalId
  }
}

output AZURE_RESOURCE_GROUP string = resourceGroup().name
output AZURE_CONTAINER_REGISTRY_ENDPOINT string = app.outputs.registryLoginServer
output APP_URL string = app.outputs.appUrl
