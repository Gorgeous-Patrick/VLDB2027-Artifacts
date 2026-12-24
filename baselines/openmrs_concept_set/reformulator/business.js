'use strict';

const Sequelize = require("sequelize");
const {
  Concept,
  Membership,
  MemberConcept
} = require('./models');

// Preserve occurrence output and recursive DFS expansion. Seen suppresses only
// expansion, never the member occurrence. The initial concept is also expanded
// when is_set=false, exactly as the Jac entry ability does.
async function workflow(actor, input) {
  const start = await Concept.findOne({
    where: {
      id: input.target_id,
      owner_id: actor
    }
  });
  if (start === null) throw new Error('Concept origin not found for actor');
  const concepts = [],
    expanded = [],
    member_rows = [],
    seen = new Set();
  async function expand(current) {
    if (seen.has(current.key)) return;
    seen.add(current.key);
    expanded.push(current.key);
    const members = await Membership.findAll({
      where: {
        parent_id: current.id,
        owner_id: actor
      },
      order: [['sort_weight', 'ASC']]
    });
    const memberconcepts_cqvu = await MemberConcept.findAll({
      where: {
        member_id: members.map(data => data.id),
        owner_id: actor
      }
    });
    for (let i = 0; i < members.length; i++) {
      const member = members[i];
      const children = memberconcepts_cqvu.filter(x => x.member_id === member.id);
      if (children.length !== 1) throw new Error('Membership must name one Concept');
      const child = children[0];
      member_rows.push(member.key);
      concepts.push(child.key);
      if (child.is_set) await expand(child);
    }
  }
  await expand(start);
  return {
    concepts,
    expanded,
    member_rows,
    membership_lookups: expanded.length
  };
}
module.exports = {
  workflow
};