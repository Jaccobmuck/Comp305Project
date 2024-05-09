using System.ComponentModel.DataAnnotations;

namespace Comp305Project.Models
{
    public class ProductLocationModel
    {
        [Key]
        public Int64 ProductLocationId { get; set; }
        public Int64? ProductId { get; set; }
        public Int64? Capacity { get; set; }
        public string? Hours  { get; set; }
        public string? Address  { get; set; }
        public Int64? PhoneNumber { get; set; }
    }
}
