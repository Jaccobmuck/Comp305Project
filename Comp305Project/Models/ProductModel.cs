using System.ComponentModel.DataAnnotations;

namespace Comp305Project.Models
{
    public class ProductModel
    {
        // name, description, price and stock are all nullable properties therefore there is a ? 
        // after it's type to represent it can be a nullable and is ok to be null
        [Key]
        public Int64 ProductId { get; set; }
        public string? Name { get; set; } 
        public string? Description { get; set; }
        public decimal? Price { get; set; }
        public Int64? Stock { get; set; }
        public DateTime dateAdded { get; set; }
        public DateTime dateUpdated { get; set; }


    }
}
