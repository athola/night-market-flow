# Deployment Checklist

## Overview

The last checks before a skill ships. Copy the gates that apply to the
skill and record the evidence beside each one.

## Pre-Deployment Gates

Skills must pass ALL gates before deployment. No exceptions.

### Gate 1: Empirical Testing Complete

#### RED Phase Verification

- [ ] 3+ baseline scenarios documented
- [ ] Tests run in fresh agent instances (no context contamination)
- [ ] Full responses captured verbatim (no editing)
- [ ] Failures categorized and analyzed
- [ ] Patterns identified across scenarios
- [ ] Compliance baseline measured (percentage)

**Evidence Required**: Baseline test documentation in `tests/baseline/`

#### GREEN Phase Verification

- [ ] Same scenarios tested with skill active
- [ ] Tests run in fresh instances (different from baseline)
- [ ] Improvement shown by the [paired test][paired]
- [ ] Compliance increase quantified
- [ ] Remaining issues documented
- [ ] Partial improvements explained

**Evidence Required**: With-skill test documentation in `tests/with-skill/`

#### REFACTOR Phase Verification

- [ ] Rationalization scenarios designed
- [ ] Adversarial testing completed
- [ ] Rationalizations documented verbatim
- [ ] A constraint and its reason added for each one that recurs
- [ ] Regression testing passed
- [ ] 3+ consecutive tests with 100% compliance

**Evidence Required**: Rationalization test documentation in `tests/rationalization/`

### Gate 2: Structure and Format

#### SKILL.md Requirements

- [ ] File named exactly `SKILL.md` (case-sensitive)
- [ ] YAML frontmatter present and valid
- [ ] Required frontmatter fields complete:
  - [ ] `name` (lowercase, hyphens, ≤64 chars)
  - [ ] `description` (third person, ≤1024 chars)
  - [ ] `version` (semver format)
  - [ ] `category` (valid category)
  - [ ] `tags` (relevant keywords)
  - [ ] `estimated_tokens` (realistic)
- [ ] Line count under 500 lines
- [ ] Markdown syntax valid
- [ ] No broken links or references

#### Module Requirements (if applicable)

- [ ] Module files in `modules/` directory
- [ ] Module files 200-400 lines each
- [ ] One level reference depth only
- [ ] All references from SKILL.md exist
- [ ] No circular references
- [ ] Module topics focused and distinct

#### Sandbox Compatibility (Claude Code 2.1.38+)

- [ ] Skill does not require runtime writes to `.claude/skills/` (blocked in sandbox mode)
- [ ] If skill creates/modifies other skills, documented as requiring non-sandbox mode

#### Script Requirements (if applicable)

- [ ] Scripts in `scripts/` directory
- [ ] Execute permissions set correctly
- [ ] Script documentation present
- [ ] Dependencies documented
- [ ] Error handling implemented
- [ ] Test coverage exists

### Gate 3: Description Optimization

#### Voice and Clarity

- [ ] Third person voice ("Guides...", "Teaches...", "Provides...")
- [ ] NOT first person ("I help...", "We teach...")
- [ ] Active, specific verbs used
- [ ] No marketing language or hyperbole
- [ ] Clear, concrete language (not vague)

#### Discovery Optimization

- [ ] Includes "Use when..." clause
- [ ] 3+ specific use cases listed
- [ ] Key discovery terms included
- [ ] Domain-specific terminology present
- [ ] At least 100 characters, and no longer than discovery needs
- [ ] Distinguishes from similar skills

#### Validation Test

- [ ] Passes `skill_validator.py` description checks
- [ ] Discovery tested with sample queries
- [ ] Activation reliable for target scenarios

### Gate 4: Content Quality

#### Core Content

- [ ] Overview section clear and complete
- [ ] Description says when to use the skill; a "When to Use" section is
  optional and adds cases the description has no room for
- [ ] Quick Start provides minimal example
- [ ] Common tasks identified
- [ ] Module references clear and specific
- [ ] No orphaned sections

#### Examples

- [ ] At least one complete example in SKILL.md
- [ ] Example shows typical usage
- [ ] Example demonstrates key features
- [ ] Additional examples in modules (if needed)
- [ ] Examples are realistic (not theoretical)

#### Instruction Strength

- [ ] Each constraint states its reason
- [ ] Each invariant names the failure it prevents
- [ ] No table pairs a thought with a rebuttal
- [ ] Exit Criteria are checkable from outside the conversation

### Gate 5: Technical Validation

#### Automated Validation

```bash
# Run skill validator
uv tool run --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/skill_validator.py"

# Expected: Exit code 0 (success)
# Acceptable: Exit code 1 (warnings only)
# Must fix: Exit code 2 (errors)
```

Validation results:
- [ ] Exit code 0 or 1
- [ ] No critical errors
- [ ] All warnings reviewed
- [ ] Validation report saved

#### Manual Checks

- [ ] YAML parses correctly
- [ ] All file references valid
- [ ] No dead links in documentation
- [ ] Token estimate verified
- [ ] Dependencies exist and load
- [ ] No syntax errors in examples

### Gate 6: Integration Testing

#### Isolation Testing

- [ ] Skill loads without errors
- [ ] No conflicts with other skills
- [ ] Dependencies resolve correctly
- [ ] Module loading works
- [ ] Scripts execute successfully

#### Workflow Testing

- [ ] Typical workflow tested end-to-end
- [ ] Edge cases verified
- [ ] Error conditions handled
- [ ] Integration with dependent skills tested
- [ ] No unexpected side effects

#### Cross-Platform Testing (if applicable)

- [ ] Tested on primary platform
- [ ] Path separators correct
- [ ] File permissions appropriate
- [ ] Scripts portable

### Gate 7: Documentation

#### User-Facing Documentation

- [ ] README.md exists (if plugin-level)
- [ ] Installation instructions clear
- [ ] Usage examples complete
- [ ] Troubleshooting section included
- [ ] Common issues documented

#### Developer Documentation

- [ ] Test results documented
- [ ] Improvement history tracked
- [ ] Known limitations listed
- [ ] Future enhancements noted
- [ ] Maintenance notes added

### Gate 8: Compliance and Standards

#### Skill Standards

- [ ] Follows modular-skills architecture patterns
- [ ] Adheres to progressive disclosure principles
- [ ] Keeps to the strength budget the hub links to
- [ ] Token efficiency optimized

#### Code Quality (for scripts)

- [ ] Type hints present (Python)
- [ ] Error handling detailed
- [ ] Logging implemented
- [ ] Security reviewed
- [ ] No hardcoded secrets

## Quick Validation Command

```bash
# Run all automated checks
make validate-skills

# Or manually:
uv tool run --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/skill_validator.py" --path /path/to/skill/SKILL.md --strict
```

The validator prints one line for each finding, then a count. It exits 0
when the skill is clean, 1 when it has warnings, and 2 when it has an
error that blocks deployment.

## Deployment Steps

After passing all gates:

### 1. Final Review

```bash
# Review checklist completion
cat deployment-checklist.md

# Verify all gates marked complete
grep "\[x\]" deployment-checklist.md
```

### 2. Version Tag

```bash
# Tag release
git tag -a skill-name-v1.0.0 -m "Release skill-name v1.0.0"

# Push tag
git push origin skill-name-v1.0.0
```

### 3. Documentation Update

```bash
# Update changelog
echo "## v1.0.0 - $(date +%Y-%m-%d)" >> CHANGELOG.md
echo "- Initial release" >> CHANGELOG.md

# Update registry (if applicable)
# Add to skill registry/catalog
```

### 4. Deployment

```bash
# Copy to your agent's skills directory (Claude Code shown)
cp -r skill-name ~/.claude/skills/

# Or install via package manager
claude-skills install skill-name

# Verify installation
claude-skills list | grep skill-name
```

### 5. Post-Deployment Verification

```bash
# Test in production environment
# Run smoke tests
# Verify skill activates correctly
# Confirm expected behavior
```

## Rollback Plan

If issues discovered post-deployment:

### Immediate Actions

1. **Document Issue**
   - Exact failure observed
   - Reproduction steps
   - Impact assessment

2. **Rollback Decision**
   - Minor issue: Hot fix acceptable?
   - Major issue: Immediate rollback required?

3. **Execute Rollback** (if needed)
   ```bash
   # Revert to previous version
   git revert skill-name-v1.0.0

   # Or restore previous version
   cp -r skill-name.backup ~/.claude/skills/skill-name
   ```

### Fix and Redeploy

1. Fix issue in development
2. Re-run affected gate checks
3. Update version number
4. Re-deploy with new version

[paired]: ../../subagent-testing/modules/testing-patterns.md#success-criteria

## Success Criteria Summary

**Minimum requirements for deployment:**

1.  **Empirical Testing**: 3+ baseline scenarios, a gain in the
    [paired test][paired], 3+ consecutive 100% compliance tests
2.  **Structure**: Valid YAML, <500 lines, proper file organization
3.  **Description**: Third person, "Use when" clause, at least 100 characters
4.  **Content**: Clear overview, examples, constraints with reasons, no orphans
5.  **Validation**: Passes `skill_validator.py` with exit code 0 or 1
6.  **Integration**: Loads without errors, no conflicts, workflows tested
7.  **Documentation**: Complete user and developer docs
8.  **Standards**: Follows the skill and script standards

**Any gate failure = DO NOT DEPLOY**

## Post-Deployment Monitoring

### Week 1: Active Monitoring

- [ ] Monitor activation rates
- [ ] Collect user feedback
- [ ] Watch for unexpected behaviors
- [ ] Review error logs
- [ ] Track compliance rates

### Week 2-4: Adjustment Period

- [ ] Analyze usage patterns
- [ ] Identify improvement opportunities
- [ ] Plan updates if needed
- [ ] Document lessons learned

### Month 2+: Maintenance

- [ ] Periodic regression testing
- [ ] Update for new best practices
- [ ] Incorporate user feedback
- [ ] Maintain compatibility

## Continuous Improvement

After deployment, track:

1. **Activation Success Rate**: How often skill activates when it should
2. **Compliance Rate**: How often the agent follows all requirements
3. **User Satisfaction**: Feedback and issue reports
4. **Performance**: Token usage, latency, context efficiency
5. **Maintenance Cost**: Time spent on updates and fixes

Use metrics to guide future improvements.
