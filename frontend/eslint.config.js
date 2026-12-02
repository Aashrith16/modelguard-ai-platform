import ts from 'typescript-eslint'
import hooks from 'eslint-plugin-react-hooks'
export default [
  { ignores: ['dist', 'dist-demo', 'node_modules'] },
  { files: ['**/*.ts', '**/*.tsx'], languageOptions: { parser: ts.parser },
    plugins: { '@typescript-eslint': ts.plugin, 'react-hooks': hooks },
    rules: { '@typescript-eslint/no-unused-vars': 'error', ...hooks.configs.recommended.rules } }
]
