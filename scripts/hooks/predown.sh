#!/bin/sh
# The app shares the Foundry resource group, so azd down would delete the Foundry resource too.
echo "azd down is blocked: it would delete the whole resource group $AZURE_RESOURCE_GROUP, including Foundry."
echo "To remove the app, delete only the resources tagged azd-env-name=$AZURE_ENV_NAME in the Azure portal."
exit 1
